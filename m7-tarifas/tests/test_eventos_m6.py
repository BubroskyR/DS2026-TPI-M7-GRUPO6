"""Los eventos de M6 que escucha M7 por RabbitMQ (RNF-09, RNF-10, RNF-13).

Casi todas las pruebas le pasan el mensaje directo al consumidor, sin RabbitMQ.
La última usa un RabbitMQ de verdad si está PRUEBAS_RABBITMQ_URL (GitHub Actions y Docker).
"""

import json
import os
import time
import uuid
from datetime import UTC, datetime

import pika
import pytest
from sqlalchemy.exc import OperationalError

from app.core.config import settings
from app.eventos import consumidor, m6
from tests.ayudas import PAGOS, crear_regla, nueva_clave, pedido_de_pago, registrar_medio

# Con la regla de auto de las pruebas: 500 + 150 × 8,2 + 20 × 18 = 2090.
CIERRE_8_KM = {"distanceKm": 8.2, "durationSeconds": 18 * 60}


def evento(tipo: str, viaje_id: str, **payload) -> dict:
    """Un evento de M6 con el sobre de su contrato (EventEnvelope)."""
    return {
        "eventId": str(uuid.uuid4()),
        "eventType": tipo,
        "eventVersion": 1,
        "occurredAt": datetime.now(UTC).isoformat(),
        "tripId": viaje_id,
        "correlationId": f"corr-{viaje_id[:8]}",
        "payload": payload,
    }


class Viaje:
    """Un viaje de M6 con su cliente, su conductor y sus eventos."""

    def __init__(self, tipo_vehiculo="CAR", reserva_id=None):
        self.id = str(uuid.uuid4())
        self.cliente = str(uuid.uuid4())
        self.conductor = str(uuid.uuid4())
        self.tipo_vehiculo = tipo_vehiculo
        self.reserva_id = reserva_id

    def creado(self) -> dict:
        return evento(
            "TripCreated",
            self.id,
            requestId=str(uuid.uuid4()),
            clientId=self.cliente,
            driverId=self.conductor,
            vehicleId=str(uuid.uuid4()),
            vehicleType=self.tipo_vehiculo,
            reservationId=self.reserva_id,
        )

    def terminado(self, **cierre) -> dict:
        return evento(
            "TripCompleted",
            self.id,
            clientId=self.cliente,
            driverId=self.conductor,
            vehicleId=str(uuid.uuid4()),
            vehicleType=self.tipo_vehiculo,
            closure={**CIERRE_8_KM, **cierre},
            startedAt="2026-11-28T10:00:00Z",
            completedAt="2026-11-28T10:18:00Z",
            durationMinutes=18,
        )

    def cancelado(self, por: str, motivo: str, desde: str) -> dict:
        return evento(
            "TripCancelled",
            self.id,
            requestId=str(uuid.uuid4()),
            clientId=self.cliente,
            driverId=self.conductor,
            cancelledBy=por,
            reason=motivo,
            previousState=desde,
            requiresRedispatch=False,
            secondsSinceCreation=300,
        )


def llega(*eventos: dict) -> list[bool]:
    """M7 recibe los eventos, uno por uno. Devuelve si cada uno quedó procesado."""
    return [consumidor.atender(json.dumps(e).encode(), esperar=lambda s: None) for e in eventos]


def pagos_del_viaje(cliente, viaje_id: str) -> list[dict]:
    return cliente.get(PAGOS, params={"viaje_id": viaje_id}).json()["items"]


def test_un_viaje_terminado_genera_su_tarifa_final_y_su_pago(cliente):
    crear_regla(cliente)
    viaje = Viaje()

    assert llega(viaje.creado(), viaje.terminado()) == [True, True]

    tarifa = cliente.get(f"/api/v1/tarifas/viajes/{viaje.id}/tarifa-final").json()
    [pago] = pagos_del_viaje(cliente, viaje.id)
    assert tarifa["desglose"]["total"] == 2090
    assert pago["monto"] == 2090
    assert pago["cliente_id"] == viaje.cliente
    assert pago["beneficiario_id"] == viaje.conductor
    # Sin medio de pago registrado, el viaje se paga en efectivo (contrato 1.1.0).
    assert pago["metodo"] == "efectivo"
    assert pago["estado"] == "aprobado"
    historial = cliente.get(f"{PAGOS}/{pago['id']}/movimientos").json()["items"]
    assert {movimiento["actor"] for movimiento in historial} == {"m6-eventos"}


def test_cobra_con_el_medio_predeterminado_del_cliente(cliente):
    crear_regla(cliente)
    viaje = Viaje()
    registrar_medio(cliente, viaje.cliente, "tarjeta")

    llega(viaje.creado(), viaje.terminado())

    [pago] = pagos_del_viaje(cliente, viaje.id)
    assert pago["metodo"] == "tarjeta"
    assert pago["estado"] == "pendiente"


def test_la_moto_usa_la_regla_de_moto_y_el_viaje_lleva_su_reserva(cliente):
    crear_regla(cliente, tipo_vehiculo="moto", tarifa_base=300)
    reserva_id = str(uuid.uuid4())
    viaje = Viaje(tipo_vehiculo="MOTORCYCLE", reserva_id=reserva_id)

    llega(viaje.creado(), viaje.terminado())

    [pago] = pagos_del_viaje(cliente, viaje.id)
    assert pago["monto"] == 1890
    assert pago["reserva_id"] == reserva_id


@pytest.mark.parametrize(
    ("como_lo_manda_m6", "tipo_vehiculo"),
    [
        ("AUTO", "auto"),  # Grupo 12
        ("MOTO", "moto"),  # Grupo 12
        ("auto", "auto"),
        ("Moto", "moto"),
    ],
)
def test_acepta_auto_y_moto_ademas_de_car_y_motorcycle(cliente, como_lo_manda_m6, tipo_vehiculo):
    # Solo hay regla para ese tipo de vehículo: si M7 lo tradujera mal, no habría cobro.
    crear_regla(cliente, tipo_vehiculo=tipo_vehiculo)
    viaje = Viaje(tipo_vehiculo=como_lo_manda_m6)

    assert llega(viaje.creado(), viaje.terminado()) == [True, True]

    [pago] = pagos_del_viaje(cliente, viaje.id)
    assert pago["monto"] == 2090


def test_con_auto_la_cancelacion_tambien_cobra_el_cargo(cliente):
    # Lo que trabó la prueba con el Grupo 12: sin TripCreated guardado no había cargo.
    crear_regla(cliente)
    viaje = Viaje(tipo_vehiculo="AUTO")
    registrar_medio(cliente, viaje.cliente, "tarjeta")

    assert llega(
        viaje.creado(), viaje.cancelado("DRIVER", "CLIENT_NO_SHOW", "DRIVER_ARRIVED")
    ) == [True, True]

    [cargo] = pagos_del_viaje(cliente, viaje.id)
    assert cargo["concepto"] == "cargo_cancelacion"
    assert cargo["monto"] == 800


def test_un_tipo_de_vehiculo_desconocido_va_a_fallidos(cliente):
    crear_regla(cliente)
    viaje = Viaje(tipo_vehiculo="BICICLETA")

    assert llega(viaje.creado()) == [False]


def test_un_evento_repetido_no_cobra_dos_veces(cliente):
    crear_regla(cliente)
    viaje = Viaje()
    terminado = viaje.terminado()

    assert llega(terminado, terminado, terminado) == [True, True, True]

    assert len(pagos_del_viaje(cliente, viaje.id)) == 1


def test_si_m6_ya_pago_por_http_el_evento_no_cobra_otra_vez(cliente):
    # El Grupo 5 registra la tarifa final y el pago por HTTP; el Grupo 12 publica el evento.
    crear_regla(cliente)
    viaje = Viaje()
    cliente.post(
        f"/api/v1/tarifas/viajes/{viaje.id}/tarifa-final",
        json={"tipo_vehiculo": "auto", "distancia_real_km": 8.2, "duracion_real_min": 18},
    )
    por_http = cliente.post(
        PAGOS,
        json=pedido_de_pago(viaje.id, cliente_id=viaje.cliente, metodo="efectivo"),
        headers=nueva_clave(),
    )

    assert llega(viaje.terminado()) == [True]

    assert [pago["id"] for pago in pagos_del_viaje(cliente, viaje.id)] == [por_http.json()["id"]]


def test_sin_trip_created_igual_cobra_el_viaje(cliente):
    crear_regla(cliente)
    viaje = Viaje()

    assert llega(viaje.terminado()) == [True]

    assert len(pagos_del_viaje(cliente, viaje.id)) == 1


def test_un_viaje_de_cero_kilometros_va_a_fallidos(cliente):
    # El contrato de M6 permite 0; el de M7 pide más de 0.
    crear_regla(cliente)
    viaje = Viaje()

    assert llega(viaje.terminado(distanceKm=0)) == [False]

    assert pagos_del_viaje(cliente, viaje.id) == []


def test_sin_regla_activa_el_viaje_va_a_fallidos(cliente):
    viaje = Viaje()

    assert llega(viaje.terminado()) == [False]


@pytest.mark.parametrize(
    ("por", "motivo", "desde"),
    [
        ("CLIENT", "CHANGE_OF_PLANS", "DRIVER_ARRIVED"),
        ("DRIVER", "CLIENT_NO_SHOW", "DRIVER_ARRIVED"),
    ],
)
def test_estas_cancelaciones_tienen_cargo(cliente, por, motivo, desde):
    crear_regla(cliente)
    viaje = Viaje()
    registrar_medio(cliente, viaje.cliente, "tarjeta")

    assert llega(viaje.creado(), viaje.cancelado(por, motivo, desde)) == [True, True]

    [cargo] = pagos_del_viaje(cliente, viaje.id)
    assert cargo["concepto"] == "cargo_cancelacion"
    assert cargo["monto"] == 800
    assert cargo["metodo"] == "tarjeta"


@pytest.mark.parametrize(
    ("por", "motivo", "desde"),
    [
        ("CLIENT", "CHANGE_OF_PLANS", "PENDING_ARRIVAL"),
        ("DRIVER", "VEHICLE_PROBLEM", "DRIVER_ARRIVED"),
        ("OPERATOR", "SECURITY_INCIDENT", "IN_PROGRESS"),
    ],
)
def test_estas_cancelaciones_no_tienen_cargo(cliente, por, motivo, desde):
    crear_regla(cliente)
    viaje = Viaje()

    assert llega(viaje.creado(), viaje.cancelado(por, motivo, desde)) == [True, True]

    assert pagos_del_viaje(cliente, viaje.id) == []


def test_una_cancelacion_con_cargo_sin_trip_created_va_a_fallidos(cliente):
    # Sin TripCreated, M7 no sabe el tipo de vehículo, y el cargo depende de su regla.
    crear_regla(cliente)
    viaje = Viaje()

    assert llega(viaje.cancelado("DRIVER", "CLIENT_NO_SHOW", "DRIVER_ARRIVED")) == [False]


def test_un_cargo_repetido_no_se_cobra_dos_veces(cliente):
    crear_regla(cliente)
    viaje = Viaje()
    cancelado = viaje.cancelado("DRIVER", "CLIENT_NO_SHOW", "DRIVER_ARRIVED")

    llega(viaje.creado(), cancelado, cancelado)

    assert len(pagos_del_viaje(cliente, viaje.id)) == 1


@pytest.mark.parametrize(
    "cuerpo",
    [
        b"esto no es JSON",
        json.dumps({"hola": "mundo"}).encode(),
        json.dumps({**evento("TripCompleted", str(uuid.uuid4())), "eventVersion": 2}).encode(),
        json.dumps(evento("TripCompleted", str(uuid.uuid4()), clientId="no-es-un-uuid")).encode(),
    ],
)
def test_un_mensaje_que_no_sirve_va_a_fallidos(cuerpo):
    assert consumidor.atender(cuerpo, esperar=lambda s: None) is False


def test_los_eventos_que_m7_no_usa_se_ignoran():
    assert llega(evento("TripStarted", str(uuid.uuid4()), clientId="x")) == [True]


def test_si_la_base_no_responde_reintenta_y_despues_sigue(cliente, monkeypatch):
    crear_regla(cliente)
    viaje = Viaje()
    procesar = m6.procesar
    fallas = iter([True, True])
    esperas = []

    def procesar_con_fallas(sesion, sobre):
        if next(fallas, False):
            raise OperationalError("SELECT 1", {}, Exception("la base no responde"))
        return procesar(sesion, sobre)

    monkeypatch.setattr(m6, "procesar", procesar_con_fallas)

    hecho = consumidor.atender(json.dumps(viaje.terminado()).encode(), esperar=esperas.append)

    assert hecho is True
    assert esperas == [1, 2]
    assert len(pagos_del_viaje(cliente, viaje.id)) == 1


def test_si_la_base_sigue_sin_responder_va_a_fallidos(monkeypatch):
    def siempre_falla(sesion, sobre):
        raise OperationalError("SELECT 1", {}, Exception("la base no responde"))

    monkeypatch.setattr(m6, "procesar", siempre_falla)
    esperas = []

    hecho = consumidor.atender(json.dumps(Viaje().terminado()).encode(), esperar=esperas.append)

    assert hecho is False
    assert esperas == [1, 2, 4]


@pytest.mark.skipif(
    not os.environ.get("PRUEBAS_RABBITMQ_URL"),
    reason="hace falta un RabbitMQ (PRUEBAS_RABBITMQ_URL)",
)
# pika 1.3.2 usa una función de fechas que Python 3.12 marca como vieja. Es solo un aviso.
@pytest.mark.filterwarnings("ignore:datetime.datetime.utcfromtimestamp:DeprecationWarning")
def test_con_rabbitmq_de_verdad(cliente, monkeypatch):
    # Una cola y un exchange propios de la prueba, para no tocar los de desarrollo.
    sufijo = uuid.uuid4().hex[:8]
    monkeypatch.setattr(settings, "eventos_m6_exchange", f"prueba-{sufijo}.events")
    monkeypatch.setattr(settings, "eventos_m6_cola", f"prueba-{sufijo}.trips")
    monkeypatch.setattr(settings, "rabbitmq_url", os.environ["PRUEBAS_RABBITMQ_URL"])
    crear_regla(cliente)
    viaje = Viaje()

    with pika.BlockingConnection(consumidor.parametros()) as conexion:
        canal = conexion.channel()
        consumidor.preparar(canal)
        # Así publica M6: exchange m6.events y routing key trip.<evento>.
        for routing_key, mensaje in (
            ("trip.completed", "un mensaje roto"),
            ("trip.created", json.dumps(viaje.creado())),
            ("trip.completed", json.dumps(viaje.terminado())),
        ):
            canal.basic_publish(settings.eventos_m6_exchange, routing_key, mensaje.encode())

        limite = time.monotonic() + 15
        consumidor.escuchar(
            consumidor.parametros(),
            seguir=lambda: time.monotonic() < limite and not pagos_del_viaje(cliente, viaje.id),
        )

        [pago] = pagos_del_viaje(cliente, viaje.id)
        assert pago["monto"] == 2090
        # El mensaje roto quedó en la cola de fallidos, para revisarlo.
        metodo, _, cuerpo = canal.basic_get(consumidor.cola_de_fallidos(), auto_ack=True)
        assert cuerpo == b"un mensaje roto"
        canal.queue_delete(settings.eventos_m6_cola)
        canal.queue_delete(consumidor.cola_de_fallidos())
        canal.exchange_delete(settings.eventos_m6_exchange)
