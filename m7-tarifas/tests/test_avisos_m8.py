"""Avisos a M8 (AVISAR_A_M8): cada pago cobrado y cada reembolso le llegan a M8 como
PAGO_CAPTURADO y REINTEGRO_REGISTRADO, sin frenar ni romper nunca un pago.

En las pruebas no hay un M8 de verdad: `M8Falso` se hace pasar por M8 y por
Keycloak y anota todo lo que M7 le manda."""

import threading
import uuid

import pytest
import requests

from app.core.config import settings
from app.services import avisos_m8
from tests.ayudas import (
    avisar,
    crear_regla,
    nueva_clave,
    pagar,
    pagar_aprobado,
    pedido_de_pago,
    viaje_terminado,
)
from tests.test_eventos_m6 import Viaje, llega

M8_URL = "http://m8.prueba:8088"
TOKEN_URL = "http://keycloak.prueba/realms/ds-2026-realm/protocol/openid-connect/token"


class Respuesta:
    def __init__(self, status_code: int, datos: dict | None = None):
        self.status_code = status_code
        self._datos = datos or {}

    def json(self) -> dict:
        return self._datos

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))


class M8Falso:
    """Reemplaza a requests.post: contesta como Keycloak y como M8."""

    def __init__(self):
        self.eventos: list[dict] = []
        self.encabezados: list[dict] = []
        self.tokens_pedidos = 0
        self.respuesta_de_m8 = 202
        self.error: Exception | None = None

    def __call__(self, url, json=None, data=None, headers=None, timeout=None):
        assert timeout == settings.m8_timeout_segundos  # nunca espera para siempre
        if self.error is not None:
            raise self.error
        if url == TOKEN_URL:
            assert data["grant_type"] == "client_credentials"
            self.tokens_pedidos += 1
            return Respuesta(200, {"access_token": "token-de-m7", "expires_in": 300})
        assert url == M8_URL + "/api/v1/eventos"
        self.eventos.append(json)
        self.encabezados.append(headers)
        return Respuesta(self.respuesta_de_m8, {"eventoId": json["eventoId"]})


@pytest.fixture
def m8(monkeypatch):
    """Avisos prendidos, contra el M8 falso. El aviso corre en el momento (no en
    otro hilo) para poder revisarlo al terminar cada pedido."""
    falso = M8Falso()
    monkeypatch.setattr(settings, "avisar_a_m8", True)
    monkeypatch.setattr(settings, "m8_url", M8_URL)
    monkeypatch.setattr(settings, "m8_client_id", "grupo-06")
    monkeypatch.setattr(settings, "m8_client_secret", "secreto")
    monkeypatch.setattr(settings, "keycloak_token_uri", TOKEN_URL)
    monkeypatch.setattr(avisos_m8.requests, "post", falso)
    monkeypatch.setattr(avisos_m8, "_en_segundo_plano", lambda funcion, *args: funcion(*args))
    avisos_m8.olvidar_token()
    yield falso
    avisos_m8.olvidar_token()


def test_apagado_por_defecto_no_le_avisa_nada_a_m8(cliente, monkeypatch):
    llamadas = []
    monkeypatch.setattr(avisos_m8.requests, "post", lambda *a, **k: llamadas.append(a))
    crear_regla(cliente)

    pago = pagar_aprobado(cliente, metodo="efectivo")
    assert cliente.post(
        f"/api/v1/pagos/{pago['id']}/reembolsos", json={"motivo": "Ajuste"}, headers=nueva_clave()
    ).status_code == 201

    assert settings.avisar_a_m8 is False
    assert llamadas == []


def test_un_pago_en_efectivo_avisa_pago_capturado(cliente, m8):
    crear_regla(cliente)
    pago = pagar(cliente, metodo="efectivo")

    assert pago["estado"] == "aprobado"
    assert m8.eventos == [
        {
            "eventoId": m8.eventos[0]["eventoId"],
            "tipo": "PAGO_CAPTURADO",
            "origen": "M7",
            "ocurridoEn": pago["actualizado_en"],
            "viajeId": pago["viaje_id"],
            "pagoId": pago["id"],
            # Solo el id del cliente: el contacto lo completa M8.
            "destinatarios": [{"usuarioId": pago["cliente_id"], "rol": "CLIENTE"}],
            "detalle": {"importe": {"monto": 2090.0, "moneda": "ARS"}},
        }
    ]
    uuid.UUID(m8.eventos[0]["eventoId"])
    assert m8.encabezados[0]["Authorization"] == "Bearer token-de-m7"


def test_con_tarjeta_avisa_recien_cuando_la_pasarela_aprueba(cliente, m8):
    crear_regla(cliente)
    pago = pagar(cliente, metodo="tarjeta")
    assert pago["estado"] == "pendiente"
    assert m8.eventos == []

    avisar(cliente, pago, "aprobado")
    assert [e["tipo"] for e in m8.eventos] == ["PAGO_CAPTURADO"]

    # La pasarela repite el aviso: M8 no recibe otro.
    avisar(cliente, pago, "aprobado")
    assert len(m8.eventos) == 1


def test_un_pago_rechazado_no_avisa(cliente, m8):
    crear_regla(cliente)
    pago = pagar(cliente, metodo="tarjeta")

    avisar(cliente, pago, "rechazado")

    assert m8.eventos == []


def test_el_mismo_pedido_de_pago_repetido_avisa_una_sola_vez(cliente, m8):
    crear_regla(cliente)
    pedido = pedido_de_pago(viaje_terminado(cliente), metodo="efectivo")
    clave = nueva_clave()

    assert cliente.post("/api/v1/pagos", json=pedido, headers=clave).status_code == 201
    assert cliente.post("/api/v1/pagos", json=pedido, headers=clave).status_code == 200

    assert len(m8.eventos) == 1


def test_un_reembolso_avisa_reintegro_registrado_con_lo_reembolsado(cliente, m8):
    crear_regla(cliente)
    pago = pagar_aprobado(cliente, metodo="efectivo")
    ruta = f"/api/v1/pagos/{pago['id']}/reembolsos"

    primero = cliente.post(ruta, json={"motivo": "Desvío", "monto": 500}, headers=nueva_clave())
    segundo = cliente.post(ruta, json={"motivo": "Desvío", "monto": 90}, headers=nueva_clave())

    assert primero.status_code == segundo.status_code == 201
    pago_capturado, reintegro_1, reintegro_2 = m8.eventos
    assert pago_capturado["tipo"] == "PAGO_CAPTURADO"
    for reintegro, reembolso, monto in ((reintegro_1, primero, 500), (reintegro_2, segundo, 90)):
        assert reintegro["tipo"] == "REINTEGRO_REGISTRADO"
        assert reintegro["pagoId"] == pago["id"]
        assert reintegro["viajeId"] == pago["viaje_id"]
        assert reintegro["ocurridoEn"] == reembolso.json()["creado_en"]
        assert reintegro["detalle"]["importe"] == {"monto": monto, "moneda": "ARS"}
    # Cada aviso tiene su propio eventoId.
    assert len({e["eventoId"] for e in m8.eventos}) == 3


def test_el_mismo_pago_siempre_manda_el_mismo_evento_id(cliente, m8):
    crear_regla(cliente)
    pago = pagar(cliente, metodo="efectivo")

    # Si el aviso se repitiera, M8 lo reconocería como el mismo y no avisaría dos veces.
    assert avisos_m8.pago_capturado(pago) == m8.eventos[0]


def test_un_pago_sin_viaje_no_se_avisa_porque_m8_exige_viaje_id():
    cargo_de_reserva = {
        "id": str(uuid.uuid4()),
        "viaje_id": None,
        "cliente_id": str(uuid.uuid4()),
        "monto": 800.0,
        "moneda": "ARS",
        "actualizado_en": "2026-12-02T12:00:00Z",
    }
    assert avisos_m8.pago_capturado(cargo_de_reserva) is None


def test_el_viaje_que_cobra_m6_por_rabbitmq_tambien_avisa(cliente, m8):
    crear_regla(cliente)
    viaje = Viaje()

    assert llega(viaje.creado(), viaje.terminado()) == [True, True]

    (evento,) = m8.eventos
    assert evento["tipo"] == "PAGO_CAPTURADO"
    assert evento["viajeId"] == viaje.id
    assert evento["destinatarios"] == [{"usuarioId": viaje.cliente, "rol": "CLIENTE"}]


def test_el_token_se_pide_una_vez_y_se_reutiliza(cliente, m8):
    crear_regla(cliente)
    pagar(cliente, metodo="efectivo")
    pagar(cliente, metodo="efectivo")

    assert len(m8.eventos) == 2
    assert m8.tokens_pedidos == 1


def test_sin_cliente_de_keycloak_el_aviso_sale_sin_token(cliente, m8, monkeypatch):
    monkeypatch.setattr(settings, "m8_client_id", None)
    crear_regla(cliente)
    pagar(cliente, metodo="efectivo")

    assert m8.tokens_pedidos == 0
    assert "Authorization" not in m8.encabezados[0]


@pytest.mark.parametrize(
    "falla",
    [requests.ConnectionError("M8 apagado"), requests.Timeout("M8 lento")],
)
def test_si_m8_no_responde_el_pago_se_registra_igual(cliente, m8, falla, caplog):
    m8.error = falla
    crear_regla(cliente)

    pago = pagar(cliente, metodo="efectivo")

    assert pago["estado"] == "aprobado"
    assert "No se pudo avisar PAGO_CAPTURADO" in caplog.text


def test_si_m8_contesta_un_error_el_pago_se_registra_igual(cliente, m8, caplog):
    m8.respuesta_de_m8 = 500
    crear_regla(cliente)

    pago = pagar(cliente, metodo="efectivo")

    assert pago["estado"] == "aprobado"
    assert "M8 respondió 500" in caplog.text


def test_el_aviso_va_en_otro_hilo_y_no_hace_esperar_al_pago(monkeypatch):
    """Sin el reemplazo de las pruebas: aunque M8 tarde, `avisar` vuelve enseguida."""
    monkeypatch.setattr(settings, "avisar_a_m8", True)
    monkeypatch.setattr(settings, "m8_url", M8_URL)
    monkeypatch.setattr(settings, "m8_client_id", None)
    m8_puede_contestar = threading.Event()
    m8_recibio = threading.Event()

    def m8_lento(url, **kwargs):
        m8_puede_contestar.wait(5)
        m8_recibio.set()
        return Respuesta(202)

    monkeypatch.setattr(avisos_m8.requests, "post", m8_lento)
    evento = avisos_m8.pago_capturado(
        {
            "id": str(uuid.uuid4()),
            "viaje_id": str(uuid.uuid4()),
            "cliente_id": str(uuid.uuid4()),
            "monto": 2090.0,
            "moneda": "ARS",
            "actualizado_en": "2026-12-02T12:00:00Z",
        }
    )

    avisos_m8.avisar(evento)  # vuelve aunque M8 todavía no contestó
    assert not m8_recibio.is_set()

    m8_puede_contestar.set()
    assert m8_recibio.wait(5)


def test_sin_url_del_token_usa_el_keycloak_de_las_claves(monkeypatch):
    monkeypatch.setattr(settings, "keycloak_token_uri", None)
    monkeypatch.setattr(
        settings,
        "keycloak_jwks_uri",
        "http://keycloak:8080/realms/ds-2026-realm/protocol/openid-connect/certs",
    )
    assert (
        avisos_m8._url_del_token()
        == "http://keycloak:8080/realms/ds-2026-realm/protocol/openid-connect/token"
    )
