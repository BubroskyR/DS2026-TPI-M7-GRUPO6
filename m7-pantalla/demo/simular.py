"""Arma datos para mostrar la pantalla del cliente (RNF-15) en la demo.

Hace lo que en el sistema completo hacen los otros módulos: M6 registra el pago
de un viaje, la pasarela avisa si lo aprobó, M9 o un operador reembolsa y un
operador liquida los viajes del conductor. Usa solo rutas del contrato de M7 y
el cliente m7-demo del Keycloak local (m7-pantalla/keycloak/configurar.sh).

Con docker compose levantado, desde la carpeta del repo:

    python3 m7-pantalla/demo/simular.py pago              # viaje de $2.090: 10 s procesándose y se aprueba
    python3 m7-pantalla/demo/simular.py pago --rechazar   # 10 s procesándose y se rechaza
    python3 m7-pantalla/demo/simular.py pasarela          # aprueba los cobros que quedaron pendientes
    python3 m7-pantalla/demo/simular.py reembolso         # devuelve la mitad del último pago aprobado
    python3 m7-pantalla/demo/simular.py reembolso --total # devuelve todo lo que queda
    python3 m7-pantalla/demo/simular.py cargo             # cargo por cancelación
    python3 m7-pantalla/demo/simular.py liquidacion       # liquida los viajes del conductor
    python3 m7-pantalla/demo/simular.py transferencia     # transfiere la última liquidación pendiente

Solo usa la biblioteca estándar de Python: no hay que instalar nada. Las claves
las lee del .env de la raíz del repo.
"""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

RAIZ_DEL_REPO = Path(__file__).resolve().parents[2]
KEYCLOAK = os.environ.get("KEYCLOAK_URL", "http://localhost:8080")
REALM = os.environ.get("KEYCLOAK_REALM", "ds-2026-realm")
M7 = os.environ.get("M7_URL", "http://localhost:8000")
CLIENTE = "cliente-prueba"
CONDUCTOR = "conductor-prueba"


def leer_env() -> dict[str, str]:
    """Las variables del .env, y encima las del sistema (si están)."""
    valores = {}
    archivo = RAIZ_DEL_REPO / ".env"
    if archivo.exists():
        for linea in archivo.read_text(encoding="utf-8").splitlines():
            linea = linea.strip()
            if linea and not linea.startswith("#") and "=" in linea:
                clave, valor = linea.split("=", 1)
                valores[clave.strip()] = valor.strip()
    for clave in ("KEYCLOAK_ADMIN_PASSWORD", "PASARELA_WEBHOOK_SECRET"):
        if os.environ.get(clave):
            valores[clave] = os.environ[clave]
    return valores


ENV = leer_env()


def falta(variable: str) -> str:
    valor = ENV.get(variable)
    if not valor:
        sys.exit(f"Falta {variable} en el .env ({RAIZ_DEL_REPO / '.env'}).")
    return valor


def pedir(metodo: str, url: str, *, json_=None, formulario=None, encabezados=None):
    """Hace la solicitud y devuelve el JSON de la respuesta (o None si no tiene)."""
    datos = None
    encabezados = dict(encabezados or {})
    if json_ is not None:
        datos = json.dumps(json_).encode()
        encabezados["Content-Type"] = "application/json"
    elif formulario is not None:
        datos = urllib.parse.urlencode(formulario).encode()
        encabezados["Content-Type"] = "application/x-www-form-urlencoded"
    solicitud = urllib.request.Request(url, data=datos, method=metodo, headers=encabezados)
    try:
        with urllib.request.urlopen(solicitud, timeout=15) as respuesta:
            cuerpo = respuesta.read()
    except urllib.error.HTTPError as error:
        cuerpo = error.read().decode(errors="replace")
        try:
            problema = json.loads(cuerpo)
            cuerpo = f"{problema.get('title', '')}. {problema.get('detail', '')}".strip(". ")
        except (ValueError, AttributeError):
            # No es un error de M7 en problem+json (por ejemplo, una página de
            # error de Keycloak): se muestra la respuesta tal como vino.
            pass
        sys.exit(f"{metodo} {url} respondió {error.code}: {cuerpo}")
    except urllib.error.URLError as error:
        sys.exit(f"No se pudo conectar con {url}: {error.reason}. ¿Está levantado docker compose?")
    return json.loads(cuerpo) if cuerpo else None


# ---- Keycloak ----


def token_de_admin() -> str:
    respuesta = pedir(
        "POST",
        f"{KEYCLOAK}/realms/master/protocol/openid-connect/token",
        formulario={
            "grant_type": "password",
            "client_id": "admin-cli",
            "username": "admin",
            "password": falta("KEYCLOAK_ADMIN_PASSWORD"),
        },
    )
    return respuesta["access_token"]


def id_del_usuario(admin: str, usuario: str) -> str:
    """El `sub` del usuario: su cliente_id o su beneficiario_id en M7."""
    encontrados = pedir(
        "GET",
        f"{KEYCLOAK}/admin/realms/{REALM}/users?" + urllib.parse.urlencode({"username": usuario, "exact": "true"}),
        encabezados={"Authorization": f"Bearer {admin}"},
    )
    if not encontrados:
        sys.exit(f"No existe el usuario {usuario}: ¿corrió el servicio keycloak-pantalla de docker compose?")
    return encontrados[0]["id"]


def token_de_m7_demo(admin: str) -> str:
    """Token del cliente m7-demo, que hace de M6 y de operador."""
    autorizacion = {"Authorization": f"Bearer {admin}"}
    clientes = pedir("GET", f"{KEYCLOAK}/admin/realms/{REALM}/clients?clientId=m7-demo", encabezados=autorizacion)
    if not clientes:
        sys.exit("No existe el cliente m7-demo: ¿corrió el servicio keycloak-pantalla de docker compose?")
    secreto = pedir(
        "GET", f"{KEYCLOAK}/admin/realms/{REALM}/clients/{clientes[0]['id']}/client-secret", encabezados=autorizacion
    )["value"]
    respuesta = pedir(
        "POST",
        f"{KEYCLOAK}/realms/{REALM}/protocol/openid-connect/token",
        formulario={"grant_type": "client_credentials", "client_id": "m7-demo", "client_secret": secreto},
    )
    return respuesta["access_token"]


# ---- M7 ----


class M7Demo:
    def __init__(self):
        admin = token_de_admin()
        self.cliente_id = id_del_usuario(admin, CLIENTE)
        self.conductor_id = id_del_usuario(admin, CONDUCTOR)
        self.token = token_de_m7_demo(admin)

    def llamar(self, metodo: str, ruta: str, cuerpo=None, *, idempotente=False):
        encabezados = {"Authorization": f"Bearer {self.token}"}
        if idempotente:
            encabezados["Idempotency-Key"] = str(uuid.uuid4())
        return pedir(metodo, f"{M7}{ruta}", json_=cuerpo, encabezados=encabezados)

    def avisar_de_la_pasarela(self, pago: dict, estado: str, espera: int) -> None:
        """La pasarela simulada avisa el resultado, como en POST /api/v1/pagos/webhooks/pasarela."""
        if espera:
            print(f"Queda procesándose {espera} s: en la pantalla se ve 'Procesando el pago'.")
            time.sleep(espera)
        pedir(
            "POST",
            f"{M7}/api/v1/pagos/webhooks/pasarela",
            json_={"referencia_externa": pago["referencia_externa"], "pago_id": pago["id"], "estado": estado},
            encabezados={"X-Webhook-Secret": falta("PASARELA_WEBHOOK_SECRET")},
        )
        print(f"La pasarela avisó: {estado}. La pantalla se actualiza sola en hasta 5 s.")


def asegurar_regla_de_auto(demo: M7Demo) -> None:
    """La tarifa y el cargo salen de la regla activa de auto: si no hay una con cargo, se crea."""
    reglas = demo.llamar("GET", "/api/v1/tarifas/reglas?tipo_vehiculo=auto&solo_activas=true")["items"]
    if reglas and reglas[0]["cargo_cancelacion"]:
        return
    demo.llamar(
        "POST",
        "/api/v1/tarifas/reglas",
        {
            "tipo_vehiculo": "auto",
            "tarifa_base": 500,
            "precio_por_km": 150,
            "precio_por_minuto": 20,
            "tarifa_minima": 1000,
            "cargo_cancelacion": 800,
        },
    )
    print("Se creó la regla de auto: $500 de base, $150 por km, $20 por minuto y $800 por cancelación.")


def pago(demo: M7Demo, args) -> None:
    # Como M6 cuando termina un viaje: primero la tarifa final y después el pago por ese total.
    asegurar_regla_de_auto(demo)
    viaje_id = str(uuid.uuid4())
    tarifa = demo.llamar(
        "POST",
        f"/api/v1/tarifas/viajes/{viaje_id}/tarifa-final",
        {"tipo_vehiculo": "auto", "distancia_real_km": args.km, "duracion_real_min": args.minutos},
    )
    nuevo = demo.llamar(
        "POST",
        "/api/v1/pagos",
        {
            "viaje_id": viaje_id,
            "cliente_id": demo.cliente_id,
            "beneficiario_id": demo.conductor_id,
            "monto": tarifa["desglose"]["total"],
        },
        idempotente=True,
    )
    print(f"M6 registró el pago {nuevo['id']} de ${nuevo['monto']} con {nuevo['metodo']}: {nuevo['estado']}.")
    if nuevo["estado"] == "pendiente":
        demo.avisar_de_la_pasarela(nuevo, "rechazado" if args.rechazar else "aprobado", args.espera)
    else:
        print("El cliente no tiene tarjeta ni billetera predeterminada: se pagó en efectivo.")


def pasarela(demo: M7Demo, args) -> None:
    """La pasarela contesta todos los cobros pendientes del cliente, por ejemplo el
    cargo que M7 cobró solo cuando el cliente agregó una tarjeta."""
    pagina = demo.llamar("GET", f"/api/v1/pagos?cliente_id={demo.cliente_id}&estado=pendiente&size=100")
    pendientes = [p for p in pagina["items"] if p.get("referencia_externa")]
    if not pendientes:
        sys.exit("El cliente no tiene cobros esperando a la pasarela.")
    for elegido in pendientes:
        demo.avisar_de_la_pasarela(elegido, "rechazado" if args.rechazar else "aprobado", 0)


def reembolso(demo: M7Demo, args) -> None:
    pagina = demo.llamar("GET", f"/api/v1/pagos?cliente_id={demo.cliente_id}&estado=aprobado&size=1")
    if not pagina["items"]:
        sys.exit("El cliente no tiene pagos aprobados: primero corré 'pago'.")
    elegido = pagina["items"][0]
    cuerpo = {"motivo": "El viaje no se completó como se esperaba (demo)"}
    if not args.total:
        mitad = (Decimal(str(elegido["monto"])) / 2).quantize(Decimal("0.01"), ROUND_HALF_UP)
        cuerpo["monto"] = float(mitad)
    hecho = demo.llamar("POST", f"/api/v1/pagos/{elegido['id']}/reembolsos", cuerpo, idempotente=True)
    print(f"Se reembolsaron ${hecho['monto']} del pago {elegido['id']}.")


def cargo(demo: M7Demo, args) -> None:
    asegurar_regla_de_auto(demo)
    nuevo = demo.llamar(
        "POST",
        "/api/v1/cargos-cancelacion",
        {
            "viaje_id": str(uuid.uuid4()),
            "cliente_id": demo.cliente_id,
            "tipo_vehiculo": "auto",
            "motivo": "El cliente canceló con el conductor en camino (demo)",
        },
        idempotente=True,
    )
    print(f"Se registró el cargo por cancelación {nuevo['id']} de ${nuevo['monto']}: {nuevo['estado']}.")
    if nuevo["estado"] == "pendiente" and nuevo.get("metodo"):
        demo.avisar_de_la_pasarela(nuevo, "rechazado" if args.rechazar else "aprobado", args.espera)
    elif nuevo["estado"] == "pendiente":
        print("El cliente no tiene tarjeta ni billetera: el cargo espera a que agregue una.")


def liquidacion(demo: M7Demo, args) -> None:
    hoy = datetime.now(timezone.utc).date()
    nueva = demo.llamar(
        "POST",
        "/api/v1/liquidaciones",
        {
            "beneficiario_id": demo.conductor_id,
            "periodo_desde": (hoy - timedelta(days=30)).isoformat(),
            "periodo_hasta": hoy.isoformat(),
        },
    )
    print(
        f"Liquidación {nueva['id']}: {len(nueva['pago_ids'])} viajes, neto ${nueva['monto_neto']} ({nueva['estado']})."
    )


def transferencia(demo: M7Demo, args) -> None:
    pagina = demo.llamar("GET", f"/api/v1/liquidaciones?beneficiario_id={demo.conductor_id}&estado=pendiente&size=1")
    if not pagina["items"]:
        sys.exit("El conductor no tiene liquidaciones pendientes: primero corré 'liquidacion'.")
    elegida = pagina["items"][0]
    referencia = f"TRF-DEMO-{uuid.uuid4().hex[:8].upper()}"
    demo.llamar(
        "POST", f"/api/v1/liquidaciones/{elegida['id']}/transferencia", {"referencia_transferencia": referencia}
    )
    print(f"Se transfirió la liquidación {elegida['id']} (comprobante {referencia}).")


def main() -> None:
    lector = argparse.ArgumentParser(description="Datos para la demo de la pantalla del cliente de M7.")
    ordenes = lector.add_subparsers(dest="orden", required=True)
    for nombre, ayuda in [("pago", "el pago de un viaje"), ("cargo", "un cargo por cancelación")]:
        orden = ordenes.add_parser(nombre, help=ayuda)
        orden.add_argument("--rechazar", action="store_true", help="la pasarela lo rechaza")
        orden.add_argument("--espera", type=int, default=10, help="segundos que queda procesándose")
        if nombre == "pago":
            orden.add_argument("--km", type=float, default=8, help="kilómetros del viaje")
            orden.add_argument("--minutos", type=float, default=19.5, help="minutos del viaje")
    ordenes.add_parser("pasarela", help="la pasarela contesta los cobros pendientes del cliente").add_argument(
        "--rechazar", action="store_true", help="la pasarela los rechaza"
    )
    ordenes.add_parser("reembolso", help="reembolsa el último pago aprobado").add_argument(
        "--total", action="store_true", help="devuelve todo lo que queda"
    )
    ordenes.add_parser("liquidacion", help="liquida los viajes del conductor de los últimos 30 días")
    ordenes.add_parser("transferencia", help="transfiere la última liquidación pendiente")
    args = lector.parse_args()

    demo = M7Demo()
    {
        "pago": pago,
        "pasarela": pasarela,
        "reembolso": reembolso,
        "cargo": cargo,
        "liquidacion": liquidacion,
        "transferencia": transferencia,
    }[args.orden](demo, args)


if __name__ == "__main__":
    main()
