"""Configuración de M7, leída de variables de entorno (RNF-06)."""

from decimal import Decimal
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# El .env está en la raíz del repo, al lado de docker-compose.yml. Dentro de
# Docker no hay .env: las variables llegan desde docker-compose.yml.
RAIZ_DEL_REPO = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=RAIZ_DEL_REPO / ".env", extra="ignore")

    # Conexión a la base propia de M7 (RNF-05). No tiene valor por defecto
    # porque lleva la clave de la base.
    database_url: str

    # Keycloak (M1): quién emite los tokens y de dónde se bajan sus claves.
    keycloak_issuer_uri: str = "http://localhost:8080/realms/ds-2026-realm"
    keycloak_jwks_uri: str = (
        "http://localhost:8080/realms/ds-2026-realm/protocol/openid-connect/certs"
    )
    # Solo para desarrollar: saltea la validación del token.
    auth_disabled: bool = False

    # Clave que manda la pasarela simulada en el encabezado X-Webhook-Secret.
    pasarela_webhook_secret: str | None = None

    # Las páginas web que pueden llamar a M7 desde el navegador (CORS), separadas
    # por comas. Por ejemplo, la pantalla del cliente: http://localhost:3000.
    # Vacío: ninguna, como hasta ahora (los módulos no usan navegador).
    cors_origenes: str = ""

    # Porcentaje de comisión de la plataforma en las liquidaciones (RF-7.8).
    comision_plataforma: Decimal = Decimal("0.20")

    # true: al arrancar, crea una regla de tarifa activa para auto y para moto si
    # no hay ninguna (app/services/reglas_iniciales.py). Para los grupos que
    # prueban su integración con M7. Apagado, M7 arranca sin reglas.
    cargar_reglas_iniciales: bool = False

    # Redis (RNF-11), para guardar la regla activa de cada tipo de vehículo.
    # Sin URL, M7 funciona sin caché.
    redis_url: str | None = None
    # Cuántos segundos dura guardada la regla activa.
    cache_regla_segundos: int = 60

    # RabbitMQ (RNF-10): de dónde escucha M7 los eventos de M6. Sin URL, el
    # consumidor no arranca; la API funciona igual.
    rabbitmq_url: str | None = None
    # Los nombres que propone el contrato de M6 hasta que el catálogo común diga otra cosa.
    eventos_m6_exchange: str = "m6.events"
    eventos_m6_cola: str = "m7.trips"

    # M8 (Notificaciones): M7 le avisa cada pago cobrado y cada reembolso, para
    # que M8 le avise al cliente y arme el comprobante (app/services/avisos_m8.py).
    # Apagado, M7 no le avisa nada a M8, como hasta ahora.
    avisar_a_m8: bool = False
    # Dónde está M8, sin la ruta. Por ejemplo, http://localhost:8088.
    m8_url: str | None = None
    # El cliente de Keycloak con el que M7 pide su token de módulo (rol SERVICIO
    # para M8). Sin cliente, el aviso sale sin token (solo para un M8 local sin
    # validación).
    m8_client_id: str | None = None
    m8_client_secret: str | None = None
    # Dónde se pide ese token. Vacío: el mismo Keycloak de KEYCLOAK_JWKS_URI.
    keycloak_token_uri: str | None = None
    # Cuántos segundos espera M7 a M8 (y a Keycloak) antes de darse por vencido.
    m8_timeout_segundos: float = 3.0


def separar_origenes(texto: str) -> list[str]:
    """"http://a, http://b" -> ["http://a", "http://b"]. Sin espacios ni elementos vacíos."""
    return [origen.strip() for origen in texto.split(",") if origen.strip()]


settings = Settings()
