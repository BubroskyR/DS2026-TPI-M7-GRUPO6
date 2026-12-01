"""CORS: la pantalla del cliente (RNF-15) llama a M7 desde el navegador.

En las pruebas, CORS_ORIGENES vale http://localhost:3000 (conftest.py).
"""

import uuid

from app.core.config import separar_origenes

PANTALLA = "http://localhost:3000"
OTRA_PAGINA = "http://pagina-de-otro.com"


def _consulta_previa(cliente, origen: str):
    # Antes de un POST con token, el navegador pregunta si puede hacerlo (OPTIONS).
    return cliente.options(
        "/api/v1/medios-pago",
        headers={
            "Origin": origen,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization, content-type",
        },
    )


def test_la_pantalla_puede_mandar_un_post_con_token(cliente):
    respuesta = _consulta_previa(cliente, PANTALLA)

    assert respuesta.status_code == 200
    assert respuesta.headers["access-control-allow-origin"] == PANTALLA
    assert "POST" in respuesta.headers["access-control-allow-methods"]
    permitidos = respuesta.headers["access-control-allow-headers"].lower()
    assert "authorization" in permitidos
    assert "content-type" in permitidos


def test_otra_pagina_no_puede_mandar_un_post(cliente):
    respuesta = _consulta_previa(cliente, OTRA_PAGINA)

    assert respuesta.status_code == 400
    assert "access-control-allow-origin" not in respuesta.headers


def test_la_pantalla_puede_leer_la_respuesta_y_el_request_id(cliente):
    respuesta = cliente.get("/api/v1/medios-pago", headers={"Origin": PANTALLA})

    assert respuesta.status_code == 200
    assert respuesta.headers["access-control-allow-origin"] == PANTALLA
    expuestos = respuesta.headers["access-control-expose-headers"].lower()
    assert "x-request-id" in expuestos
    assert "retry-after" in expuestos


def test_los_errores_tambien_llevan_el_permiso(cliente):
    # Si no, el navegador esconde el error y la pantalla no puede explicarlo.
    respuesta = cliente.get(f"/api/v1/pagos/{uuid.uuid4()}", headers={"Origin": PANTALLA})

    assert respuesta.status_code == 404
    assert respuesta.headers["access-control-allow-origin"] == PANTALLA


def test_otra_pagina_no_recibe_el_permiso(cliente):
    respuesta = cliente.get("/api/v1/medios-pago", headers={"Origin": OTRA_PAGINA})

    assert "access-control-allow-origin" not in respuesta.headers


def test_los_origenes_se_separan_por_comas():
    assert separar_origenes("http://a:3000, http://b ,,") == ["http://a:3000", "http://b"]
    assert separar_origenes("") == []
