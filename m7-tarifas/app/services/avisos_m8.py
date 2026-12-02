"""Avisos a M8 (Notificaciones): cada pago cobrado y cada reembolso.

M8 le avisa al cliente y arma su comprobante (RF-8.4). Su contrato pide que M7
le informe por HTTP, en `POST /api/v1/eventos`, dos tipos de evento:

- `PAGO_CAPTURADO`: un pago quedó aprobado (cobrado).
- `REINTEGRO_REGISTRADO`: se registró un reembolso de un pago.

Los dos llevan `pagoId` y `viajeId` (M8 los exige) y el importe. Como
destinatario va solo el id del cliente con el rol CLIENTE: M7 no tiene su email
ni su teléfono (son de M2), y los dos M8 (Grupos 7 y 10) lo aceptan así, porque
el contacto lo completan ellos.

Reglas para no romper nada:
- Está apagado por defecto (AVISAR_A_M8=false en el .env).
- Nunca frena ni rompe un pago: el aviso sale en segundo plano, después de
  guardar el pago, espera a M8 como mucho M8_TIMEOUT_SEGUNDOS y, si M8 no
  responde o contesta un error, solo queda anotado en el log.
- El mismo pago o reembolso siempre manda el mismo `eventoId` (la clave de
  idempotencia de M8): si el aviso se repite, M8 no avisa dos veces.
- En el log van los ids, nunca datos personales (RNF-19).
"""

import logging
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import requests

from app.core.config import settings

log = logging.getLogger("m7.avisos_m8")

RUTA_EVENTOS = "/api/v1/eventos"

# Con este espacio de nombres, el eventoId sale siempre igual para el mismo
# pago o reembolso (uuid5). Es un UUID fijo cualquiera: no hay que cambiarlo.
_ESPACIO_DE_IDS = uuid.UUID("6f1c2e4a-7a37-4f0e-9d1b-3c8e5a2b7d70")

# Dos hilos alcanzan: los avisos son pocos y cortos.
_hilos = ThreadPoolExecutor(max_workers=2, thread_name_prefix="aviso-m8")

# El token de módulo se pide una vez y se reutiliza hasta poco antes de que venza.
_token = {"valor": None, "vence": 0.0}
_candado_token = threading.Lock()


def activado() -> bool:
    """True si hay que avisarle a M8: AVISAR_A_M8=true y M8_URL completa."""
    return settings.avisar_a_m8 and bool(settings.m8_url)


def pago_capturado(pago: dict) -> dict | None:
    """El evento PAGO_CAPTURADO de un pago aprobado (el pago como lo devuelve la API).

    None si el pago no tiene viaje (un cargo de una reserva): M8 exige `viajeId`.
    """
    return _evento(
        "PAGO_CAPTURADO",
        clave=f"pago-capturado:{pago['id']}",
        pago=pago,
        monto=pago["monto"],
        ocurrido_en=pago["actualizado_en"],
    )


def reintegro_registrado(pago: dict, reembolso: dict) -> dict | None:
    """El evento REINTEGRO_REGISTRADO de un reembolso, con el importe reembolsado.

    None si el pago no tiene viaje: M8 exige `viajeId`.
    """
    return _evento(
        "REINTEGRO_REGISTRADO",
        clave=f"reintegro-registrado:{reembolso['id']}",
        pago=pago,
        monto=reembolso["monto"],
        ocurrido_en=reembolso["creado_en"],
    )


def avisar(evento: dict | None) -> None:
    """Manda el aviso a M8 en segundo plano y vuelve enseguida.

    No hace nada si los avisos están apagados o si no hay evento.
    """
    if evento is None or not activado():
        return
    _en_segundo_plano(enviar, evento)


def enviar(evento: dict) -> bool:
    """Le manda el evento a M8 y espera su respuesta. True si M8 lo recibió.

    Nunca lanza un error: si algo falla, lo anota en el log y devuelve False.
    """
    url = settings.m8_url.rstrip("/") + RUTA_EVENTOS
    try:
        encabezados = {"X-Request-Id": f"m7-{evento['eventoId']}"}
        token = _token_de_modulo()
        if token is not None:
            encabezados["Authorization"] = f"Bearer {token}"
        respuesta = requests.post(
            url, json=evento, headers=encabezados, timeout=settings.m8_timeout_segundos
        )
    except Exception as error:  # M8 o Keycloak caídos, lentos o con otra respuesta
        log.warning(
            "No se pudo avisar %s del pago %s a M8: %s",
            evento["tipo"],
            evento["pagoId"],
            type(error).__name__,
        )
        return False
    if respuesta.status_code not in (200, 202):
        log.warning(
            "M8 respondió %s al aviso %s del pago %s",
            respuesta.status_code,
            evento["tipo"],
            evento["pagoId"],
        )
        return False
    log.info("M8 recibió el aviso %s del pago %s", evento["tipo"], evento["pagoId"])
    return True


def _evento(tipo: str, *, clave: str, pago: dict, monto, ocurrido_en: str) -> dict | None:
    """El cuerpo que pide M8 (EventoEntrada de su contrato)."""
    if pago.get("viaje_id") is None:
        log.info("El pago %s no tiene viaje: no se avisa %s a M8", pago["id"], tipo)
        return None
    return {
        "eventoId": str(uuid.uuid5(_ESPACIO_DE_IDS, clave)),
        "tipo": tipo,
        "origen": "M7",
        "ocurridoEn": ocurrido_en,
        "viajeId": pago["viaje_id"],
        "pagoId": pago["id"],
        "destinatarios": [{"usuarioId": pago["cliente_id"], "rol": "CLIENTE"}],
        "detalle": {
            "importe": {"monto": float(monto), "moneda": pago.get("moneda", "ARS")},
        },
    }


def _token_de_modulo() -> str | None:
    """El token de M7 como módulo (client_credentials), o None si no hay cliente configurado."""
    if not (settings.m8_client_id and settings.m8_client_secret):
        return None
    with _candado_token:
        if _token["valor"] and time.monotonic() < _token["vence"]:
            return _token["valor"]
        respuesta = requests.post(
            _url_del_token(),
            data={
                "grant_type": "client_credentials",
                "client_id": settings.m8_client_id,
                "client_secret": settings.m8_client_secret,
            },
            timeout=settings.m8_timeout_segundos,
        )
        respuesta.raise_for_status()
        datos = respuesta.json()
        _token["valor"] = datos["access_token"]
        # Se pide otro 30 segundos antes de que venza.
        _token["vence"] = time.monotonic() + max(int(datos.get("expires_in", 60)) - 30, 0)
        return _token["valor"]


def _url_del_token() -> str:
    """KEYCLOAK_TOKEN_URI o, si está vacía, la del mismo Keycloak de KEYCLOAK_JWKS_URI
    (.../protocol/openid-connect/certs -> .../protocol/openid-connect/token)."""
    if settings.keycloak_token_uri:
        return settings.keycloak_token_uri
    return settings.keycloak_jwks_uri.rsplit("/", 1)[0] + "/token"


def _en_segundo_plano(funcion, *argumentos) -> None:
    """Corre la función en otro hilo, sin esperarla. Las pruebas la cambian por una
    que corre en el momento."""
    _hilos.submit(funcion, *argumentos)


def olvidar_token() -> None:
    """Borra el token guardado (para las pruebas)."""
    with _candado_token:
        _token["valor"] = None
        _token["vence"] = 0.0
