"""Caché en Redis (RNF-11): la regla de tarifa activa de cada tipo de vehículo.

Las estimaciones (RF-7.1) son lo que más se pide y casi siempre usan la misma
regla. M7 la guarda en Redis por un rato (TTL, `CACHE_REGLA_SEGUNDOS`) y la
borra apenas un operador crea o cambia una regla (invalidación).

La base sigue siendo la que manda:
- Solo las estimaciones usan la caché. La tarifa final y los cargos, que son
  plata, siempre leen la regla de la base.
- Sin `REDIS_URL`, M7 funciona igual, sin caché.
- Si Redis no responde, M7 lee la base y deja de intentar con Redis por un rato,
  para no sumar demoras a cada solicitud (RNF-13).
"""

import json
import logging
import time
import uuid
from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache

import redis
from redis.backoff import NoBackoff
from redis.retry import Retry

from app.core.config import settings

log = logging.getLogger("m7")

# Si Redis no contesta en este tiempo, M7 sigue con la base.
ESPERA_MAXIMA_SEGUNDOS = 0.5
# Después de una falla, M7 no vuelve a probar Redis hasta que pase este tiempo.
PAUSA_TRAS_UNA_FALLA_SEGUNDOS = 30

_pausado_hasta = 0.0

# Los importes de la regla que se guardan.
_IMPORTES = ("tarifa_base", "precio_por_km", "precio_por_minuto", "tarifa_minima")


@dataclass(frozen=True)
class ReglaGuardada:
    """Los datos de la regla que necesita una estimación."""

    id: uuid.UUID
    tarifa_base: Decimal
    precio_por_km: Decimal
    precio_por_minuto: Decimal
    tarifa_minima: Decimal


def _clave(tipo_vehiculo: str) -> str:
    return f"m7:regla-activa:{tipo_vehiculo}"


@lru_cache
def _conexion(url: str) -> redis.Redis:
    return redis.Redis.from_url(
        url,
        socket_connect_timeout=ESPERA_MAXIMA_SEGUNDOS,
        socket_timeout=ESPERA_MAXIMA_SEGUNDOS,
        # Sin reintentos: si falla, la regla se lee de la base en el acto.
        retry=Retry(NoBackoff(), 0),
    )


def _redis() -> redis.Redis | None:
    """La conexión a Redis, o None si no está configurado o está en pausa por una falla."""
    if not settings.redis_url or time.monotonic() < _pausado_hasta:
        return None
    return _conexion(settings.redis_url)


def _fallo(accion: str, error: Exception) -> None:
    global _pausado_hasta
    _pausado_hasta = time.monotonic() + PAUSA_TRAS_UNA_FALLA_SEGUNDOS
    log.warning(
        "Redis no responde al %s (%s): M7 usa la base por %s segundos",
        accion,
        type(error).__name__,
        PAUSA_TRAS_UNA_FALLA_SEGUNDOS,
    )


def leer_regla(tipo_vehiculo: str) -> ReglaGuardada | None:
    """La regla activa guardada en Redis, o None si no está (o Redis no responde)."""
    conexion = _redis()
    if conexion is None:
        return None
    try:
        guardada = conexion.get(_clave(tipo_vehiculo))
    except redis.RedisError as error:
        _fallo("leer", error)
        return None
    if guardada is None:
        return None
    datos = json.loads(guardada)
    return ReglaGuardada(
        id=uuid.UUID(datos["id"]),
        **{campo: Decimal(datos[campo]) for campo in _IMPORTES},
    )


def guardar_regla(tipo_vehiculo: str, regla) -> None:
    """Guarda la regla activa por `CACHE_REGLA_SEGUNDOS`."""
    conexion = _redis()
    if conexion is None:
        return
    datos = {"id": str(regla.id), **{campo: str(getattr(regla, campo)) for campo in _IMPORTES}}
    try:
        conexion.set(_clave(tipo_vehiculo), json.dumps(datos), ex=settings.cache_regla_segundos)
    except redis.RedisError as error:
        _fallo("guardar", error)


def olvidar_regla(tipo_vehiculo: str) -> None:
    """Borra la regla guardada: la próxima estimación la vuelve a leer de la base."""
    conexion = _redis()
    if conexion is None:
        return
    try:
        conexion.delete(_clave(tipo_vehiculo))
    except redis.RedisError as error:
        # No se pudo borrar: como mucho, la regla vieja dura hasta su vencimiento.
        _fallo("borrar", error)
