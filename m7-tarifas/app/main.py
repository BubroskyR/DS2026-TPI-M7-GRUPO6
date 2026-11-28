"""Punto de entrada de la API de M7: Tarifas, Pagos y Liquidaciones."""

import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from sqlalchemy.exc import SQLAlchemyError

from app import models  # noqa: F401  (registra las tablas antes de crearlas)
from app.core import db, registro
from app.core.cuerpo import ControlDeCuerpoMiddleware
from app.core.errores import registrar_manejadores
from app.core.request_id import RequestIdMiddleware, anotar_ids_de_la_ruta
from app.routers import cancelaciones, liquidaciones, medios_pago, pagos, reembolsos, salud, tarifas

# Los logs salen en JSON, con el X-Request-Id de cada solicitud (RNF-14).
registro.configurar()
log = logging.getLogger("m7")


@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    # Al arrancar se crean las tablas que falten. Si la base todavía no
    # responde, la API arranca igual y /health avisa con 503.
    try:
        db.crear_tablas()
    except SQLAlchemyError:
        log.exception("No se pudieron crear las tablas al arrancar")
    yield


app = FastAPI(
    title="M7: Tarifas, Pagos y Liquidaciones",
    version="0.3.0",
    lifespan=ciclo_de_vida,
    dependencies=[Depends(anotar_ids_de_la_ruta)],
)
# El último middleware que se agrega es el primero que recibe la solicitud:
# así el X-Request-Id también va en las respuestas 413 y 415.
app.add_middleware(ControlDeCuerpoMiddleware)
app.add_middleware(RequestIdMiddleware)
registrar_manejadores(app)
app.include_router(salud.router)
app.include_router(tarifas.router)
app.include_router(pagos.router)
app.include_router(reembolsos.router)
app.include_router(cancelaciones.router)
app.include_router(medios_pago.router)
app.include_router(liquidaciones.router)
