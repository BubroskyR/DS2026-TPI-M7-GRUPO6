"""Los eventos de M6 (Viajes) que escucha M7 por RabbitMQ (RNF-10).

El contrato oficial de M6 dice que M6 publica `TripCompleted`, "que dispara el
cobro (M7)", y `TripCancelled`, del que "M7 calcula el eventual cargo de
cancelación". M7 también escucha `TripCreated`, porque es el único que trae el
tipo de vehículo y la reserva del viaje.

| Evento        | Qué hace M7                                                        |
| ------------- | ------------------------------------------------------------------ |
| TripCreated   | Guarda el tipo de vehículo, el cliente y la reserva del viaje      |
| TripCompleted | Calcula la tarifa final y registra el pago (RF-7.1, RF-7.3)        |
| TripCancelled | Si corresponde, registra el cargo por cancelación (RF-7.4)         |

Cada evento se procesa una sola vez aunque llegue repetido (RNF-09): M7 anota
su `eventId`, y además el pago y el cargo son únicos por viaje. Si M6 ya los
registró por HTTP (como hace el Grupo 5), el evento no los repite.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import registro
from app.core.errores import ErrorDeDominio
from app.core.seguridad import PERMISOS, Usuario
from app.models.eventos import EventoProcesado, ViajeDeM6
from app.schemas.pagos import CargoCancelacionNuevo, PagoNuevo
from app.schemas.tarifas import TarifaFinalNueva
from app.services import pagos, tarifas

# Así figura M6 en el historial de los pagos que registra por eventos (RF-7.7).
M6 = Usuario(sub="m6-eventos", permisos=PERMISOS, roles=frozenset())
# Cómo nombra M6 los vehículos: su contrato oficial dice CAR y MOTORCYCLE (así los
# manda el Grupo 5), y el Grupo 12 manda AUTO y MOTO, como M2, M3, M4, M8 y M9.
# M7 acepta los cuatro, en mayúsculas o minúsculas.
TIPOS_DE_VEHICULO = {"CAR": "auto", "MOTORCYCLE": "moto", "AUTO": "auto", "MOTO": "moto"}
TipoDeVehiculo = Annotated[
    Literal["CAR", "MOTORCYCLE", "AUTO", "MOTO"],
    BeforeValidator(lambda valor: valor.upper() if isinstance(valor, str) else valor),
]


class EventoNoProcesable(Exception):
    """El evento no se puede procesar y repetirlo no cambia nada: va a la cola de fallidos."""


class Sobre(BaseModel):
    """El sobre común de los eventos de M6 (EventEnvelope)."""

    model_config = ConfigDict(extra="ignore")

    eventId: uuid.UUID
    eventType: str
    eventVersion: int
    occurredAt: datetime
    tripId: uuid.UUID
    correlationId: str | None = None
    payload: dict


class _Payload(BaseModel):
    model_config = ConfigDict(extra="ignore")


class ViajeCreado(_Payload):
    clientId: uuid.UUID
    vehicleType: TipoDeVehiculo
    reservationId: uuid.UUID | None = None


class Cierre(_Payload):
    distanceKm: Decimal
    # La duración exacta: el contrato de M6 dice que es la que M7 usa para tarifar.
    durationSeconds: int


class ViajeTerminado(_Payload):
    clientId: uuid.UUID
    driverId: uuid.UUID
    vehicleType: TipoDeVehiculo
    closure: Cierre


class ViajeCancelado(_Payload):
    clientId: uuid.UUID
    driverId: uuid.UUID
    cancelledBy: Literal["CLIENT", "DRIVER", "OPERATOR"]
    reason: str
    previousState: str


def leer_sobre(mensaje: dict) -> Sobre:
    """El sobre del evento. Si no es un evento de M6, EventoNoProcesable."""
    try:
        sobre = Sobre.model_validate(mensaje)
    except ValidationError as error:
        raise EventoNoProcesable(f"No es un evento de M6: {_primer_error(error)}") from None
    if sobre.eventVersion != 1:
        raise EventoNoProcesable(f"M7 entiende la versión 1 del evento, no la {sobre.eventVersion}")
    return sobre


def procesar(sesion: Session, sobre: Sobre) -> str:
    """Hace lo que corresponde con el evento, una sola vez. Devuelve qué hizo."""
    registro.anotar(viaje_id=sobre.tripId)
    if sesion.get(EventoProcesado, sobre.eventId) is not None:
        return "repetido: ya estaba procesado"

    atender = _QUE_HACER.get(sobre.eventType)
    resultado = atender(sesion, sobre) if atender else "ignorado: M7 no usa este evento"

    sesion.add(
        EventoProcesado(
            evento_id=sobre.eventId,
            tipo=sobre.eventType,
            viaje_id=sobre.tripId,
            resultado=resultado,
        )
    )
    try:
        sesion.commit()
    except IntegrityError:
        # Otro consumidor lo procesó al mismo tiempo.
        sesion.rollback()
        return "repetido: ya estaba procesado"
    return resultado


def _viaje_creado(sesion: Session, sobre: Sobre) -> str:
    datos = _payload(ViajeCreado, sobre)
    if sesion.get(ViajeDeM6, sobre.tripId) is None:
        sesion.add(
            ViajeDeM6(
                viaje_id=sobre.tripId,
                tipo_vehiculo=TIPOS_DE_VEHICULO[datos.vehicleType],
                cliente_id=datos.clientId,
                reserva_id=datos.reservationId,
            )
        )
    return "viaje guardado"


def _viaje_terminado(sesion: Session, sobre: Sobre) -> str:
    """El cobro del viaje: la tarifa final y el pago por ese total (RF-7.1, RF-7.3).

    Sin `metodo`: M7 usa el medio predeterminado del cliente y, si no tiene, efectivo.
    """
    datos = _payload(ViajeTerminado, sobre)
    tarifa = _tarifa_final(sesion, sobre.tripId, datos)
    viaje = sesion.get(ViajeDeM6, sobre.tripId)
    pedido = PagoNuevo(
        viaje_id=sobre.tripId,
        reserva_id=viaje.reserva_id if viaje else None,
        cliente_id=datos.clientId,
        beneficiario_id=datos.driverId,
        monto=tarifa.total,
    )
    try:
        pago, _ = pagos.registrar_pago(sesion, _clave(sobre), pedido, M6)
    except ErrorDeDominio as error:
        if error.type_ == "/errores/pago-ya-registrado":
            return "el viaje ya tenía su pago"
        raise _sin_procesar(error) from None
    registro.anotar(pago_id=pago["id"])
    return f"pago registrado: {pago['estado']}"


def _tarifa_final(sesion: Session, viaje_id: uuid.UUID, datos: ViajeTerminado):
    try:
        pedido = TarifaFinalNueva(
            tipo_vehiculo=TIPOS_DE_VEHICULO[datos.vehicleType],
            distancia_real_km=datos.closure.distanceKm,
            duracion_real_min=Decimal(datos.closure.durationSeconds) / 60,
        )
    except ValidationError:
        raise EventoNoProcesable(
            "La distancia y la duración del viaje tienen que ser mayores que 0"
        ) from None
    try:
        return tarifas.registrar_tarifa_final(sesion, viaje_id, pedido)
    except ErrorDeDominio as error:
        if error.type_ == "/errores/tarifa-final-ya-registrada":
            return tarifas.obtener_tarifa_final(sesion, viaje_id)
        raise _sin_procesar(error) from None


def _viaje_cancelado(sesion: Session, sobre: Sobre) -> str:
    """El cargo por cancelación (RF-7.4), con la regla acordada con M6 (Grupo 5):
    lo paga el cliente si cancela cuando el conductor ya llegó, o si el conductor
    cancela porque el cliente no se presentó."""
    datos = _payload(ViajeCancelado, sobre)
    cancelo_tarde = datos.cancelledBy == "CLIENT" and datos.previousState == "DRIVER_ARRIVED"
    no_se_presento = datos.cancelledBy == "DRIVER" and datos.reason == "CLIENT_NO_SHOW"
    if not (cancelo_tarde or no_se_presento):
        return f"sin cargo: {datos.cancelledBy} canceló con {datos.reason}"

    viaje = sesion.get(ViajeDeM6, sobre.tripId)
    if viaje is None:
        raise EventoNoProcesable(
            "No llegó el TripCreated del viaje: M7 no sabe su tipo de vehículo para el cargo"
        )
    pedido = CargoCancelacionNuevo(
        viaje_id=sobre.tripId,
        reserva_id=viaje.reserva_id,
        cliente_id=datos.clientId,
        tipo_vehiculo=viaje.tipo_vehiculo,
        motivo=datos.reason,
    )
    try:
        cargo, _ = pagos.registrar_cargo(sesion, _clave(sobre), pedido, M6)
    except ErrorDeDominio as error:
        if error.type_ == "/errores/cargo-ya-registrado":
            return "el viaje ya tenía su cargo"
        if error.type_ == "/errores/sin-cargo-de-cancelacion":
            return "sin cargo: la regla del vehículo no tiene cargo por cancelación"
        raise _sin_procesar(error) from None
    registro.anotar(pago_id=cargo["id"])
    return f"cargo registrado: {cargo['estado']}"


_QUE_HACER = {
    "TripCreated": _viaje_creado,
    "TripCompleted": _viaje_terminado,
    "TripCancelled": _viaje_cancelado,
}


def _payload(esquema: type[_Payload], sobre: Sobre):
    try:
        return esquema.model_validate(sobre.payload)
    except ValidationError as error:
        raise EventoNoProcesable(
            f"El payload de {sobre.eventType} no es válido: {_primer_error(error)}"
        ) from None


def _clave(sobre: Sobre) -> str:
    # La Idempotency-Key del pago o del cargo sale del evento: si llega dos veces, es la misma.
    return f"m6-evento-{sobre.eventId}"


def _sin_procesar(error: ErrorDeDominio) -> Exception:
    # Si la pasarela no responde (503), vale la pena reintentar; lo demás no cambia reintentando.
    if error.status == 503:
        return error
    return EventoNoProcesable(f"{error.title}. {error.detail or ''}".strip())


def _primer_error(error: ValidationError) -> str:
    primero = error.errors()[0]
    return f"{'.'.join(str(parte) for parte in primero['loc'])}: {primero['msg']}"
