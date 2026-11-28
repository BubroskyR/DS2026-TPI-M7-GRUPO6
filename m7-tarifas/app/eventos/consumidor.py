"""Consumidor de los eventos de M6 en RabbitMQ (RNF-10). Corre aparte de la API:

    python -m app.eventos.consumidor

Usa lo que propone el contrato de M6 mientras el catálogo común no diga otra
cosa: el exchange `m6.events` (tipo topic) y una cola propia de M7, `m7.trips`,
con las routing keys `trip.created`, `trip.completed` y `trip.cancelled`.
Los nombres se pueden cambiar con variables de entorno (RNF-06).

Qué pasa si algo falla (RNF-09 y RNF-13):
- Un mensaje se confirma (ack) recién cuando M7 terminó de procesarlo. Si el
  consumidor se cae antes, RabbitMQ lo vuelve a entregar y M7 no lo repite.
- Si la base o la pasarela no responden, M7 reintenta 3 veces, esperando 1, 2
  y 4 segundos. Si sigue sin poder, o si el mensaje no sirve, lo manda a la
  cola `m7.trips.fallidos` para revisarlo a mano: nunca se queda trabado.
- Si RabbitMQ no responde, vuelve a conectarse esperando cada vez más, hasta 30 segundos.
"""

import json
import logging
import time
import uuid
from collections.abc import Callable

import pika
from pika.exceptions import AMQPConnectionError, AMQPError
from sqlalchemy.exc import OperationalError

from app.core import db, registro
from app.core.config import settings
from app.core.errores import ErrorDeDominio
from app.eventos import m6

log = logging.getLogger("m7.eventos")

ROUTING_KEYS = ("trip.created", "trip.completed", "trip.cancelled")
ESPERAS_ENTRE_REINTENTOS = (1, 2, 4)
ESPERA_MAXIMA_PARA_RECONECTAR = 30


def cola_de_fallidos() -> str:
    return f"{settings.eventos_m6_cola}.fallidos"


def preparar(canal) -> None:
    """Declara el exchange de M6, la cola de M7 con sus routing keys y la cola de fallidos."""
    canal.exchange_declare(settings.eventos_m6_exchange, exchange_type="topic", durable=True)
    canal.queue_declare(cola_de_fallidos(), durable=True)
    canal.queue_declare(
        settings.eventos_m6_cola,
        durable=True,
        # Lo que M7 rechaza va a la cola de fallidos, no se pierde.
        arguments={
            "x-dead-letter-exchange": "",
            "x-dead-letter-routing-key": cola_de_fallidos(),
        },
    )
    for routing_key in ROUTING_KEYS:
        canal.queue_bind(settings.eventos_m6_cola, settings.eventos_m6_exchange, routing_key)
    # De a 10 mensajes por vez: los demás esperan en la cola.
    canal.basic_qos(prefetch_count=10)


def atender(cuerpo: bytes, esperar: Callable[[float], None] = time.sleep) -> bool:
    """Procesa un mensaje. Devuelve True si quedó hecho (ack) y False si va a fallidos."""
    registro.empezar_solicitud(uuid.uuid4().hex)
    try:
        sobre = m6.leer_sobre(json.loads(cuerpo))
    except (ValueError, m6.EventoNoProcesable) as error:
        log.error("Mensaje descartado: %s", error)
        return False
    # El mismo id de correlación que trae el evento (RNF-14).
    registro.empezar_solicitud(sobre.correlationId or str(sobre.eventId))
    datos = {"evento_id": str(sobre.eventId), "tipo_evento": sobre.eventType}

    for intento, espera in enumerate((*ESPERAS_ENTRE_REINTENTOS, None), start=1):
        try:
            with db.SesionLocal() as sesion:
                resultado = m6.procesar(sesion, sobre)
            log.info("Evento procesado: %s", resultado, extra=datos)
            return True
        except m6.EventoNoProcesable as error:
            log.error("Evento no procesable: %s", error, extra=datos)
            return False
        except (OperationalError, ErrorDeDominio) as error:
            # La base o la pasarela no responden: puede andar en un rato.
            if espera is None:
                log.error("Evento sin procesar tras %s intentos: %s", intento, error, extra=datos)
                return False
            log.warning(
                "Intento %s fallido (%s): reintento en %s s", intento, error, espera, extra=datos
            )
            esperar(espera)
        except Exception:
            # Un error que M7 no esperaba: queda en el log y el mensaje va a fallidos.
            log.exception("Error inesperado con el evento", extra=datos)
            return False
    return False


def escuchar(parametros: pika.URLParameters, seguir: Callable[[], bool] = lambda: True) -> None:
    """Escucha la cola de M7 mientras `seguir()` sea verdadero."""
    with pika.BlockingConnection(parametros) as conexion:
        canal = conexion.channel()
        preparar(canal)
        log.info(
            "Escuchando los eventos de M6: exchange %s, cola %s",
            settings.eventos_m6_exchange,
            settings.eventos_m6_cola,
        )
        # Cada segundo sin mensajes vuelve a mirar `seguir()`.
        for metodo, _, cuerpo in canal.consume(settings.eventos_m6_cola, inactivity_timeout=1):
            if metodo is not None:
                if atender(cuerpo):
                    canal.basic_ack(metodo.delivery_tag)
                else:
                    canal.basic_reject(metodo.delivery_tag, requeue=False)
            if not seguir():
                break
        canal.cancel()


def parametros() -> pika.URLParameters:
    datos = pika.URLParameters(settings.rabbitmq_url)
    # Sin bloqueos indefinidos (RNF-13): si RabbitMQ no contesta, se corta y se reintenta.
    datos.socket_timeout = 5
    datos.blocked_connection_timeout = 30
    datos.connection_attempts = 1
    datos.heartbeat = 30
    return datos


def main() -> None:
    registro.configurar()
    if not settings.rabbitmq_url:
        log.error("Falta RABBITMQ_URL: el consumidor de eventos no arranca")
        raise SystemExit(1)
    db.crear_tablas()
    espera = 1
    while True:
        comienzo = time.monotonic()
        try:
            escuchar(parametros())
        except (AMQPConnectionError, AMQPError, OSError) as error:
            # Si venía andando bien un rato, se vuelve a empezar con poca espera.
            if time.monotonic() - comienzo > 60:
                espera = 1
            log.warning(
                "RabbitMQ no responde (%s): reintento en %s s", type(error).__name__, espera
            )
            time.sleep(espera)
            espera = min(espera * 2, ESPERA_MAXIMA_PARA_RECONECTAR)


if __name__ == "__main__":
    main()
