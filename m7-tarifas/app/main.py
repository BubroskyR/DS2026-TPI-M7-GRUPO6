"""Punto de entrada de la API de M7: Tarifas, Pagos y Liquidaciones."""

import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError

from app import models  # noqa: F401  (registra las tablas antes de crearlas)
from app.core import db, registro
from app.core.config import separar_origenes, settings
from app.core.cuerpo import ControlDeCuerpoMiddleware
from app.core.errores import registrar_manejadores
from app.core.request_id import RequestIdMiddleware, anotar_ids_de_la_ruta
from app.routers import cancelaciones, liquidaciones, medios_pago, pagos, reembolsos, salud, tarifas
from app.services import reglas_iniciales

# Los logs salen en JSON, con el X-Request-Id de cada solicitud (RNF-14).
registro.configurar()
log = logging.getLogger("m7")


@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    # Al arrancar se crean las tablas que falten. Si la base todavía no
    # responde, la API arranca igual y /health avisa con 503.
    try:
        db.crear_tablas()
        # Solo si CARGAR_REGLAS_INICIALES=true: una regla para auto y otra para moto.
        if settings.cargar_reglas_iniciales:
            with db.SesionLocal() as sesion:
                reglas_iniciales.cargar(sesion)
    except SQLAlchemyError:
        log.exception("No se pudieron crear las tablas o las reglas iniciales al arrancar")
    yield


app = FastAPI(
    title="M7: Tarifas, Pagos y Liquidaciones",
    version="0.4.0",
    lifespan=ciclo_de_vida,
    dependencies=[Depends(anotar_ids_de_la_ruta)],
)
# El último middleware que se agrega es el primero que recibe la solicitud:
# así el X-Request-Id también va en las respuestas 413 y 415.
app.add_middleware(ControlDeCuerpoMiddleware)
app.add_middleware(RequestIdMiddleware)
# La pantalla del cliente (RNF-15) llama a M7 desde el navegador, y el navegador
# solo se lo permite si M7 dice qué páginas pueden hacerlo (CORS). Se agrega
# último para que las respuestas de error también lleven ese permiso.
if origenes := separar_origenes(settings.cors_origenes):
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origenes,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Request-Id"],
        # Los encabezados de la respuesta que la pantalla puede leer.
        expose_headers=["Location", "Retry-After", "X-Request-Id"],
    )
registrar_manejadores(app)
app.include_router(salud.router)
app.include_router(tarifas.router)
app.include_router(pagos.router)
app.include_router(reembolsos.router)
app.include_router(cancelaciones.router)
app.include_router(medios_pago.router)
app.include_router(liquidaciones.router)
