"""Prueba end-to-end (E2E) del recorrido crítico de M7.

A diferencia de las pruebas de `tests/` (que usan `TestClient` y SQLite en
memoria), esta le habla por HTTP a la API real levantada con Docker Compose,
con PostgreSQL y Redis de verdad. Recorre el flujo completo de un viaje:
estimación -> tarifa final -> medio de pago -> pago (autorización y captura)
-> idempotencia -> reembolso parcial -> liquidación -> consultas.

Solo corre si está definida la variable E2E_BASE_URL (por ejemplo
http://localhost:8000). Sin esa variable se omite, así `pytest` normal (que
solo mira `tests/`, ver pytest.ini) no se ve afectado.

PASARELA_WEBHOOK_SECRET tiene que ser el mismo secreto que usa la API para
validar el encabezado X-Webhook-Secret del aviso de la pasarela (el que está
en el .env contra el que se corre). En el job `e2e` de CI es "ci-descartable".
"""

import os
import uuid
from datetime import date, timedelta

import httpx2
import pytest

BASE_URL = os.getenv("E2E_BASE_URL")
WEBHOOK_SECRET = os.getenv("PASARELA_WEBHOOK_SECRET", "ci-descartable")

pytestmark = pytest.mark.skipif(
    not BASE_URL, reason="E2E_BASE_URL no definida: se omite la prueba E2E"
)

REGLA_AUTO = {
    "tipo_vehiculo": "auto",
    "tarifa_base": 500,
    "precio_por_km": 150,
    "precio_por_minuto": 20,
    "tarifa_minima": 1000,
    "cargo_cancelacion": 800,
}


@pytest.fixture(scope="module")
def api():
    with httpx2.Client(base_url=BASE_URL, timeout=10.0) as cliente:
        yield cliente


def test_flujo_critico_de_un_viaje(api):
    # 1. La API está viva y conectada a la base.
    respuesta = api.get("/health")
    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json()["status"] == "ok"

    # 2. Una regla de tarifa activa para autos.
    respuesta = api.post("/api/v1/tarifas/reglas", json=REGLA_AUTO)
    assert respuesta.status_code == 201, respuesta.text

    # 3. Estimación del viaje, antes de confirmarlo.
    respuesta = api.post(
        "/api/v1/tarifas/estimaciones",
        json={"tipo_vehiculo": "auto", "distancia_km": 8.2, "duracion_estimada_min": 18},
    )
    assert respuesta.status_code == 200, respuesta.text
    estimacion = respuesta.json()
    assert estimacion["desglose"]["total"] == 2090

    # 4. Tarifa final, cuando el viaje termina.
    viaje_id = str(uuid.uuid4())
    respuesta = api.post(
        f"/api/v1/tarifas/viajes/{viaje_id}/tarifa-final",
        json={"tipo_vehiculo": "auto", "distancia_real_km": 8.2, "duracion_real_min": 18},
    )
    assert respuesta.status_code == 201, respuesta.text
    tarifa_final = respuesta.json()
    total = tarifa_final["desglose"]["total"]
    assert total == 2090

    # 5. El cliente registra un medio de pago (tarjeta).
    cliente_id = str(uuid.uuid4())
    beneficiario_id = str(uuid.uuid4())
    respuesta = api.post(
        "/api/v1/medios-pago",
        json={
            "cliente_id": cliente_id,
            "tipo": "tarjeta",
            "token_pasarela": f"tok-{uuid.uuid4().hex}",
            "alias": "Visa E2E",
            "predeterminado": True,
        },
    )
    assert respuesta.status_code == 201, respuesta.text

    # 6. Pago (autorización): queda pendiente hasta que avise la pasarela.
    pedido_de_pago = {
        "viaje_id": viaje_id,
        "cliente_id": cliente_id,
        "beneficiario_id": beneficiario_id,
        "monto": total,
        "metodo": "tarjeta",
    }
    clave_idempotencia = {"Idempotency-Key": str(uuid.uuid4())}
    respuesta = api.post(
        "/api/v1/pagos", json=pedido_de_pago, headers=clave_idempotencia
    )
    assert respuesta.status_code == 201, respuesta.text
    pago = respuesta.json()
    assert pago["estado"] == "pendiente"
    assert pago["referencia_externa"]
    pago_id = pago["id"]

    # 7. Idempotencia: repetir la misma orden no registra un segundo pago.
    repetido = api.post("/api/v1/pagos", json=pedido_de_pago, headers=clave_idempotencia)
    assert repetido.status_code == 200, repetido.text
    assert repetido.json()["id"] == pago_id
    assert "Location" not in repetido.headers

    # 8. Pago (captura): la pasarela avisa que aprobó el cobro.
    respuesta = api.post(
        "/api/v1/pagos/webhooks/pasarela",
        json={"referencia_externa": pago["referencia_externa"], "pago_id": pago_id, "estado": "aprobado"},
        headers={"X-Webhook-Secret": WEBHOOK_SECRET},
    )
    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json()["estado"] == "aprobado"

    # 9. Reembolso parcial.
    respuesta = api.post(
        f"/api/v1/pagos/{pago_id}/reembolsos",
        json={"monto": 90, "motivo": "Ajuste E2E"},
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert respuesta.status_code == 201, respuesta.text

    respuesta = api.get(f"/api/v1/pagos/{pago_id}")
    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json()["estado"] == "reembolsado_parcial"

    # 10. Liquidación del beneficiario (el pago reembolsado en parte cuenta
    # como cobrado). El período cubre varios días alrededor de hoy, para no
    # fallar por el desfasaje horario Argentina/UTC.
    hoy = date.today()
    respuesta = api.post(
        "/api/v1/liquidaciones",
        json={
            "beneficiario_id": beneficiario_id,
            "periodo_desde": (hoy - timedelta(days=2)).isoformat(),
            "periodo_hasta": (hoy + timedelta(days=2)).isoformat(),
        },
    )
    assert respuesta.status_code == 201, respuesta.text
    liquidacion = respuesta.json()
    assert pago_id in liquidacion["pago_ids"]
    liquidacion_id = liquidacion["id"]

    # 11. Consultas: pago, historial, liquidación y saldo.
    assert api.get(f"/api/v1/pagos/{pago_id}/movimientos").status_code == 200
    assert api.get(f"/api/v1/liquidaciones/{liquidacion_id}").status_code == 200
    assert api.get(f"/api/v1/liquidaciones/saldos/{beneficiario_id}").status_code == 200
