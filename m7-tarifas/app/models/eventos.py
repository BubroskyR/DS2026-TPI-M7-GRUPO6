"""Tablas de los eventos de M6 que escucha M7 por RabbitMQ (RNF-09, RNF-10)."""

import uuid
from datetime import datetime

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, FechaHora, ahora


class EventoProcesado(Base):
    """Cada evento que M7 ya procesó. RabbitMQ puede entregar dos veces el mismo
    mensaje: si su `eventId` está acá, no se vuelve a procesar (RNF-09)."""

    __tablename__ = "eventos_procesados"

    evento_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    # TripCreated, TripCompleted o TripCancelled.
    tipo: Mapped[str] = mapped_column(String(30))
    viaje_id: Mapped[uuid.UUID] = mapped_column(index=True)
    # Qué hizo M7, por ejemplo "pago registrado" o "sin cargo".
    resultado: Mapped[str] = mapped_column(String(200))
    procesado_en: Mapped[datetime] = mapped_column(FechaHora, default=ahora)


class ViajeDeM6(Base):
    """Lo que M7 necesita saber de un viaje desde que se crea (TripCreated).

    TripCancelled no trae el tipo de vehículo ni la reserva, y el cargo por
    cancelación depende de la regla del tipo de vehículo (RF-7.4).
    """

    __tablename__ = "viajes_de_m6"

    viaje_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    # auto o moto (M6 dice CAR o MOTORCYCLE, o AUTO o MOTO).
    tipo_vehiculo: Mapped[str] = mapped_column(String(10))
    cliente_id: Mapped[uuid.UUID]
    reserva_id: Mapped[uuid.UUID | None]
    creado_en: Mapped[datetime] = mapped_column(FechaHora, default=ahora)
