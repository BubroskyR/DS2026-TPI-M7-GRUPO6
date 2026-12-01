"""Reglas de tarifa iniciales, para que otro grupo pruebe M7 sin crear una regla a mano.

M7 arranca sin reglas: las crea un operador con POST /api/v1/tarifas/reglas.
Sin regla activa, la estimación responde 422. Los grupos que levantan M7 solo
para probar su integración pueden poner CARGAR_REGLAS_INICIALES=true en el .env:
al arrancar, M7 crea una regla activa para cada tipo de vehículo que no tenga una.
Viene apagado para que M7 siga arrancando vacío, como en la demo.
"""

import logging
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.tarifas import ReglaTarifa

log = logging.getLogger("m7")

# Los mismos valores que usa la prueba de carga (rendimiento/recorrido-critico.js)
# para el auto. La moto sale un poco más barata.
REGLAS_INICIALES = {
    "auto": {
        "tarifa_base": Decimal("500"),
        "precio_por_km": Decimal("150"),
        "precio_por_minuto": Decimal("20"),
        "tarifa_minima": Decimal("1000"),
        "cargo_cancelacion": Decimal("800"),
    },
    "moto": {
        "tarifa_base": Decimal("300"),
        "precio_por_km": Decimal("90"),
        "precio_por_minuto": Decimal("12"),
        "tarifa_minima": Decimal("600"),
        "cargo_cancelacion": Decimal("500"),
    },
}


def cargar(sesion: Session) -> list[str]:
    """Crea la regla inicial de cada tipo de vehículo que no tenga una activa.

    Devuelve los tipos a los que les creó una regla. Si ya hay una activa (por
    ejemplo, porque un operador la creó o porque M7 ya arrancó antes), no la toca.
    """
    creadas = []
    for tipo_vehiculo, valores in REGLAS_INICIALES.items():
        hay_activa = sesion.scalar(
            select(ReglaTarifa.id).where(
                ReglaTarifa.tipo_vehiculo == tipo_vehiculo, ReglaTarifa.activa.is_(True)
            )
        )
        if hay_activa is not None:
            continue
        sesion.add(ReglaTarifa(tipo_vehiculo=tipo_vehiculo, activa=True, **valores))
        try:
            sesion.commit()
        except IntegrityError:
            # Otra copia de M7 la creó al mismo tiempo: la base deja una sola activa.
            sesion.rollback()
            continue
        creadas.append(tipo_vehiculo)
        log.info("Regla de tarifa inicial creada para %s", tipo_vehiculo)
    return creadas
