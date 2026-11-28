"""Logs estructurados (RNF-14) sin datos sensibles (RNF-19)."""

import json
import logging
import uuid

import pytest

from app.core import registro
from tests.ayudas import (
    PAGOS,
    crear_regla,
    nueva_clave,
    pedido_de_pago,
    registrar_medio,
    viaje_terminado,
)


@pytest.fixture
def lineas(caplog):
    """Las líneas JSON que escribió M7 durante la prueba (sin las del cliente de prueba)."""
    caplog.set_level(logging.INFO)
    formato = registro.FormatoJson()
    return lambda: [
        json.loads(formato.format(record))
        for record in caplog.records
        if record.name.startswith(("m7", "uvicorn"))
    ]


def solicitudes(lineas) -> list[dict]:
    return [linea for linea in lineas() if linea["mensaje"] == "Solicitud atendida"]


def test_cada_solicitud_deja_una_linea_json_con_su_x_request_id(cliente, lineas):
    pago_id = uuid.uuid4()

    respuesta = cliente.get(f"{PAGOS}/{pago_id}", headers={"X-Request-Id": "pedido-123"})

    assert respuesta.status_code == 404
    [linea] = solicitudes(lineas)
    assert linea["request_id"] == "pedido-123"
    assert linea["metodo"] == "GET"
    assert linea["ruta"] == f"{PAGOS}/{pago_id}"
    assert linea["estado"] == 404
    assert linea["nivel"] == "INFO"
    assert linea["duracion_ms"] >= 0
    # El id de la URL también va, para seguir el pago en los logs.
    assert linea["pago_id"] == str(pago_id)


def test_sin_x_request_id_la_linea_lleva_el_que_genero_m7(cliente, lineas):
    respuesta = cliente.get("/health")

    [linea] = solicitudes(lineas)
    assert linea["request_id"] == respuesta.headers["X-Request-Id"]


def test_el_pago_de_un_viaje_deja_el_viaje_y_el_pago_en_el_log(cliente, lineas):
    crear_regla(cliente)
    pedido = pedido_de_pago(viaje_terminado(cliente), metodo="efectivo")

    respuesta = cliente.post(PAGOS, json=pedido, headers=nueva_clave())

    assert respuesta.status_code == 201, respuesta.text
    linea = solicitudes(lineas)[-1]
    assert linea["ruta"] == PAGOS
    assert linea["viaje_id"] == pedido["viaje_id"]
    assert linea["pago_id"] == respuesta.json()["id"]


def test_un_pago_rechazado_tambien_deja_el_viaje_en_el_log(cliente, lineas):
    crear_regla(cliente)
    pedido = pedido_de_pago(viaje_terminado(cliente), metodo="efectivo", monto=1)

    respuesta = cliente.post(PAGOS, json=pedido, headers=nueva_clave())

    assert respuesta.status_code == 422
    linea = solicitudes(lineas)[-1]
    assert linea["estado"] == 422
    assert linea["viaje_id"] == pedido["viaje_id"]
    assert "pago_id" not in linea


def test_los_logs_no_tienen_tokens_ni_datos_de_tarjetas(cliente, lineas):
    registrar_medio(cliente, str(uuid.uuid4()), token_pasarela="tok-secreto-de-tarjeta")
    cliente.get(
        PAGOS,
        params={"cliente_id": str(uuid.uuid4())},
        headers={"Authorization": "Bearer token-secreto"},
    )

    todo = json.dumps(lineas())
    assert "tok-secreto-de-tarjeta" not in todo
    assert "token-secreto" not in todo
    # Tampoco los parámetros de la URL: solo la ruta.
    assert "cliente_id" not in todo


def test_un_error_inesperado_deja_la_excepcion_en_la_misma_linea(caplog):
    caplog.set_level(logging.INFO)
    try:
        raise ValueError("algo salió mal")
    except ValueError:
        logging.getLogger("m7").exception("Falló algo")

    linea = json.loads(registro.FormatoJson().format(caplog.records[-1]))
    assert linea["nivel"] == "ERROR"
    assert linea["mensaje"] == "Falló algo"
    assert "ValueError: algo salió mal" in linea["excepcion"]
