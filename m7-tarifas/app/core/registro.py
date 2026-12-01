"""Logs estructurados (RNF-14), sin datos sensibles (RNF-19).

Cada línea del log es un objeto JSON con la fecha, el nivel y el mensaje. Si la
línea es de una solicitud, también lleva su X-Request-Id y los ids de negocio
que se conozcan (viaje, reserva, pago o liquidación). Así se puede seguir un
viaje o un pago entre los logs de varios módulos.

Nunca se escriben tokens, claves, encabezados ni cuerpos de las solicitudes.
"""

import json
import logging
import sys
import uuid
from contextvars import ContextVar
from datetime import UTC, datetime

from opentelemetry import trace

# Los ids de negocio que llevan los logs (RNF-14: solicitud, viaje o reserva).
IDS_DE_NEGOCIO = ("viaje_id", "reserva_id", "pago_id", "liquidacion_id")
# Datos de una línea que se agregan con `extra=`, por ejemplo en la línea de cada solicitud.
DATOS_EXTRA = ("metodo", "ruta", "estado", "duracion_ms", "evento_id", "tipo_evento")

_request_id: ContextVar[str | None] = ContextVar("request_id", default=None)
_ids: ContextVar[dict[str, str] | None] = ContextVar("ids_de_negocio", default=None)


def empezar_solicitud(request_id: str) -> None:
    """Marca el comienzo de una solicitud (o de un mensaje): sus logs llevan este id."""
    _request_id.set(request_id)
    # Un diccionario nuevo por solicitud. Se modifica, no se reemplaza, para que
    # los ids que anota la ruta también aparezcan en la línea final de la solicitud.
    _ids.set({})


def anotar(**ids: uuid.UUID | str | None) -> None:
    """Agrega ids de negocio a los logs de la solicitud actual. Ignora los vacíos."""
    actuales = _ids.get()
    if actuales is None:
        actuales = {}
        _ids.set(actuales)
    for nombre, valor in ids.items():
        if nombre in IDS_DE_NEGOCIO and valor is not None:
            actuales[nombre] = str(valor)


class FormatoJson(logging.Formatter):
    """Una línea JSON por cada log."""

    def format(self, record: logging.LogRecord) -> str:
        linea = {
            "fecha": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "nivel": record.levelname,
            "logger": record.name,
            "mensaje": record.getMessage(),
        }
        request_id = getattr(record, "request_id", None)
        if request_id:
            linea["request_id"] = request_id
        # Con una traza activa (Grafana Cloud, RNF-14), el log se puede
        # correlacionar con ella. Sin OpenTelemetry configurado, el span
        # actual es un no-op con contexto inválido y no agrega nada.
        contexto = trace.get_current_span().get_span_context()
        if contexto.is_valid:
            linea["trace_id"] = format(contexto.trace_id, "032x")
        linea.update(getattr(record, "ids_de_negocio", None) or {})
        for nombre in DATOS_EXTRA:
            if hasattr(record, nombre):
                linea[nombre] = getattr(record, nombre)
        if record.exc_info:
            linea["excepcion"] = self.formatException(record.exc_info)
        return json.dumps(linea, ensure_ascii=False, default=str)


_fabrica_original = logging.getLogRecordFactory()


def _registro_con_contexto(*args, **kwargs) -> logging.LogRecord:
    # Cada log guarda el id de la solicitud y los ids de negocio en el momento
    # en que se escribe, aunque se formatee después.
    record = _fabrica_original(*args, **kwargs)
    record.request_id = _request_id.get()
    ids = _ids.get()
    record.ids_de_negocio = dict(ids) if ids else {}
    return record


class _SalidaEstandar(logging.StreamHandler):
    """Escribe en la salida estándar de cada momento (pytest la reemplaza mientras prueba)."""

    @property
    def stream(self):
        return sys.stdout

    @stream.setter
    def stream(self, _valor) -> None:
        pass


def configurar(nivel: str = "INFO") -> None:
    """Todos los logs (los de M7 y los de uvicorn) salen en JSON por la salida estándar."""
    logging.setLogRecordFactory(_registro_con_contexto)
    raiz = logging.getLogger()
    if not any(isinstance(manejador, _SalidaEstandar) for manejador in raiz.handlers):
        salida = _SalidaEstandar()
        salida.setFormatter(FormatoJson())
        raiz.addHandler(salida)
    raiz.setLevel(nivel)
    for nombre in ("uvicorn", "uvicorn.error"):
        logger = logging.getLogger(nombre)
        logger.handlers = []
        logger.propagate = True
    # La línea de cada solicitud la escribe M7 (request_id.py), con su X-Request-Id.
    logging.getLogger("uvicorn.access").disabled = True
    # pika cuenta cada canal que abre: solo interesan sus avisos y errores.
    logging.getLogger("pika").setLevel(logging.WARNING)
