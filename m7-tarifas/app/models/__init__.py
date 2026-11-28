"""Tablas de la base de M7. Cada archivo de esta carpeta define las de una parte del módulo.

Cada archivo nuevo se importa acá, para que crear_tablas() encuentre sus tablas al arrancar.
"""

from app.models import (  # noqa: F401
    eventos,
    idempotencia,
    liquidaciones,
    medios_pago,
    pagos,
    tarifas,
)
