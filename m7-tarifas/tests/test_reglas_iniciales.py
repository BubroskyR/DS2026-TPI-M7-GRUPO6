"""Reglas de tarifa iniciales (CARGAR_REGLAS_INICIALES): para que otro grupo pruebe M7
sin crear una regla a mano."""

from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.services import reglas_iniciales
from tests.ayudas import REGLAS, crear_regla

ESTIMACION = {"tipo_vehiculo": "auto", "distancia_km": 8.2, "duracion_estimada_min": 18}


def arrancar_m7(monkeypatch, prendida: bool) -> None:
    """Arranca M7 (como al levantar el contenedor) con la opción prendida o apagada."""
    monkeypatch.setattr(settings, "cargar_reglas_iniciales", prendida)
    with TestClient(app):
        pass


def test_apagada_m7_arranca_sin_reglas_y_la_estimacion_da_422(monkeypatch):
    arrancar_m7(monkeypatch, prendida=False)

    with TestClient(app) as cliente:
        assert cliente.get(REGLAS).json()["items"] == []
        assert cliente.post("/api/v1/tarifas/estimaciones", json=ESTIMACION).status_code == 422


def test_prendida_crea_una_regla_activa_para_auto_y_otra_para_moto(monkeypatch):
    arrancar_m7(monkeypatch, prendida=True)

    with TestClient(app) as cliente:
        reglas = cliente.get(REGLAS).json()["items"]
        assert sorted(r["tipo_vehiculo"] for r in reglas) == ["auto", "moto"]
        assert all(r["activa"] for r in reglas)
        # 500 + 150 × 8,2 + 20 × 18 = 2090 pesos.
        estimacion = cliente.post("/api/v1/tarifas/estimaciones", json=ESTIMACION)
        assert estimacion.status_code == 200
        assert estimacion.json()["desglose"]["total"] == 2090


def test_al_volver_a_arrancar_no_crea_otra(monkeypatch):
    arrancar_m7(monkeypatch, prendida=True)
    arrancar_m7(monkeypatch, prendida=True)

    with TestClient(app) as cliente:
        assert len(cliente.get(REGLAS).json()["items"]) == 2


def test_no_toca_la_regla_que_creo_un_operador(cliente, sesion):
    del_operador = crear_regla(cliente, tarifa_base=700)

    creadas = reglas_iniciales.cargar(sesion)

    assert creadas == ["moto"]
    activa_de_auto = cliente.get(REGLAS, params={"tipo_vehiculo": "auto"}).json()["items"]
    assert [r["id"] for r in activa_de_auto] == [del_operador["id"]]
