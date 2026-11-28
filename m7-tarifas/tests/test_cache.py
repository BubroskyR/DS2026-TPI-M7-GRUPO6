"""Caché de la regla activa en Redis (RNF-11) y qué pasa si Redis no responde (RNF-13).

Con PRUEBAS_REDIS_URL usan un Redis de verdad (en GitHub Actions y en Docker).
Si no, usan un Redis de mentira en memoria, así corren sin Docker.
"""

import logging
import os
import time
import uuid

import pytest
from sqlalchemy import update

from app.core import cache, db
from app.core.config import settings
from app.models.tarifas import ReglaTarifa
from tests.ayudas import REGLAS, crear_regla

ESTIMACIONES = "/api/v1/tarifas/estimaciones"
VIAJE_8_KM = {"tipo_vehiculo": "auto", "distancia_km": 8.2, "duracion_estimada_min": 18}
CLAVE_AUTO = "m7:regla-activa:auto"


class RedisEnMemoria:
    """Lo poco de Redis que usa M7, con su vencimiento."""

    def __init__(self):
        self.datos: dict[str, tuple[bytes, float]] = {}

    def get(self, clave):
        valor, vence = self.datos.get(clave, (None, 0))
        return valor if time.monotonic() < vence else None

    def set(self, clave, valor, ex):
        self.datos[clave] = (valor.encode(), time.monotonic() + ex)

    def delete(self, clave):
        self.datos.pop(clave, None)

    def ttl(self, clave):
        _, vence = self.datos.get(clave, (None, 0))
        return round(vence - time.monotonic())


@pytest.fixture
def redis_de_prueba(monkeypatch):
    """Activa la caché para la prueba, con Redis de verdad o en memoria."""
    monkeypatch.setattr(cache, "_pausado_hasta", 0.0)
    url = os.environ.get("PRUEBAS_REDIS_URL")
    if url:
        monkeypatch.setattr(settings, "redis_url", url)
        conexion = cache._conexion(url)
        conexion.delete(CLAVE_AUTO)
        yield conexion
        conexion.delete(CLAVE_AUTO)
    else:
        en_memoria = RedisEnMemoria()
        monkeypatch.setattr(settings, "redis_url", "redis://en-memoria")
        monkeypatch.setattr(cache, "_conexion", lambda url: en_memoria)
        yield en_memoria


def cambiar_en_la_base(regla_id: str, **valores) -> None:
    """Cambia la regla directo en la base, sin pasar por M7: la caché no se entera."""
    with db.engine.begin() as conexion:
        conexion.execute(
            update(ReglaTarifa).where(ReglaTarifa.id == uuid.UUID(regla_id)).values(**valores)
        )


def test_la_estimacion_guarda_la_regla_activa_con_vencimiento(cliente, redis_de_prueba):
    crear_regla(cliente)

    respuesta = cliente.post(ESTIMACIONES, json=VIAJE_8_KM)

    assert respuesta.status_code == 200
    assert redis_de_prueba.get(CLAVE_AUTO) is not None
    assert 0 < redis_de_prueba.ttl(CLAVE_AUTO) <= settings.cache_regla_segundos


def test_la_segunda_estimacion_usa_la_regla_guardada(cliente, redis_de_prueba):
    regla = crear_regla(cliente)
    primera = cliente.post(ESTIMACIONES, json=VIAJE_8_KM).json()
    # Si la segunda leyera la base, el total cambiaría.
    cambiar_en_la_base(regla["id"], tarifa_base=900)

    segunda = cliente.post(ESTIMACIONES, json=VIAJE_8_KM).json()

    assert segunda == primera


def test_una_regla_nueva_borra_la_guardada(cliente, redis_de_prueba):
    crear_regla(cliente)
    cliente.post(ESTIMACIONES, json=VIAJE_8_KM)

    nueva = crear_regla(cliente, tarifa_base=900)
    respuesta = cliente.post(ESTIMACIONES, json=VIAJE_8_KM).json()

    assert respuesta["regla_id"] == nueva["id"]
    assert respuesta["desglose"]["tarifa_base"] == 900


def test_cambiar_la_regla_borra_la_guardada(cliente, redis_de_prueba):
    regla = crear_regla(cliente)
    cliente.post(ESTIMACIONES, json=VIAJE_8_KM)

    cambio = cliente.patch(f"{REGLAS}/{regla['id']}", json={"tarifa_base": 900})
    respuesta = cliente.post(ESTIMACIONES, json=VIAJE_8_KM).json()

    assert cambio.status_code == 200
    assert respuesta["desglose"]["tarifa_base"] == 900


def test_la_tarifa_final_siempre_lee_la_base(cliente, redis_de_prueba):
    regla = crear_regla(cliente)
    cliente.post(ESTIMACIONES, json=VIAJE_8_KM)
    cambiar_en_la_base(regla["id"], tarifa_base=900)

    respuesta = cliente.post(
        f"/api/v1/tarifas/viajes/{uuid.uuid4()}/tarifa-final",
        json={"tipo_vehiculo": "auto", "distancia_real_km": 8.2, "duracion_real_min": 18},
    )

    assert respuesta.status_code == 201
    assert respuesta.json()["desglose"]["tarifa_base"] == 900


def test_si_redis_no_responde_estima_con_la_base(cliente, monkeypatch, caplog):
    # Un puerto donde no escucha nadie: la conexión falla en el acto.
    monkeypatch.setattr(settings, "redis_url", "redis://127.0.0.1:1/0")
    monkeypatch.setattr(cache, "_pausado_hasta", 0.0)
    crear_regla(cliente)

    respuesta = cliente.post(ESTIMACIONES, json=VIAJE_8_KM)

    assert respuesta.status_code == 200
    assert respuesta.json()["desglose"]["total"] == 2090
    assert any("Redis no responde" in record.getMessage() for record in caplog.records)
    # Por un rato no lo vuelve a intentar, para no demorar cada solicitud.
    assert cache._pausado_hasta > time.monotonic()
    assert cache._redis() is None


def test_sin_redis_configurado_no_hay_cache(cliente, monkeypatch, caplog):
    monkeypatch.setattr(settings, "redis_url", None)
    caplog.set_level(logging.WARNING)
    crear_regla(cliente)

    respuesta = cliente.post(ESTIMACIONES, json=VIAJE_8_KM)

    assert respuesta.status_code == 200
    assert not caplog.records
