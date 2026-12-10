#!/usr/bin/env bash
# Levanta M7 junto con el M8 (Notificaciones) del Grupo 7 en la misma
# computadora y prueba que M7 le avise los pagos y los reembolsos.
#
# Hace solo lo que dice la sección "Avisos a M8" del README:
# - Levanta M7 con el aviso a M8 prendido (AVISAR_A_M8=true, M8 en el puerto
#   8088 y el cliente grupo-06 del Keycloak de la cátedra). No cambia el .env:
#   esos valores se pasan solo a este arranque.
# - Baja el repo del Grupo 7 (FRRe-DS/2026-07-TPI) al lado de este, si no está,
#   le mueve RabbitMQ a los puertos 5673 y 15673 (5672 y 15672 son los de M7),
#   le crea su .env y lo levanta. El M8 del Grupo 7 no trae Keycloak: usa el de
#   M7, en el puerto 8080, por eso se levanta después.
# - Hace un pago y un reembolso con m7-pantalla/demo/simular.py y muestra lo
#   que anotaron M7 y M8, y los comprobantes que armó M8.
#
# Uso, desde la carpeta del repo:
#   ./integracion/con-m8-grupo7.sh            levanta los dos y hace la prueba
#   ./integracion/con-m8-grupo7.sh levantar   solo levanta los dos
#   ./integracion/con-m8-grupo7.sh probar     solo la prueba (con los dos levantados)
#   ./integracion/con-m8-grupo7.sh apagar     apaga M8 y deja M7 como dice su .env
#
# Con --sin-armar no vuelve a armar las imágenes: es más rápido y no necesita
# internet, si ya se armaron una vez (por ejemplo, el día de la presentación).
#
# Necesita Docker, git y python3, y el .env de M7 con sus claves (README).
# Funciona en Linux y en Mac. En Windows, ver docs/integracion-m8-grupo7.md.
set -euo pipefail

RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
CARPETA_M8="${CARPETA_M8:-$(dirname "$RAIZ")/2026-07-TPI}"
REPO_M8="https://github.com/FRRe-DS/2026-07-TPI.git"
REALM="$RAIZ/contratos/keycloak/realm-config/ds-2026-realm.json"
KEYCLOAK="http://localhost:8080/realms/ds-2026-realm"
CONTENEDOR_M8="m8-notificaciones-api"

paso() { printf '\n==> %s\n' "$*"; }
falla() { printf '\nERROR: %s\n' "$*" >&2; exit 1; }

# M7 con el archivo que agrega host.docker.internal (Docker en Linux no lo trae).
m7() {
  (cd "$RAIZ" && docker compose -f docker-compose.yml -f integracion/con-m8-grupo7.compose.yml "$@")
}

m8() {
  (cd "$CARPETA_M8" && docker compose "$@")
}

# La clave de un cliente grupo-XX en el realm de la cátedra (submódulo contratos).
clave_de() {
  python3 - "$REALM" "$1" <<'PY'
import json, sys
realm = json.load(open(sys.argv[1], encoding="utf-8"))
print(next(c["secret"] for c in realm["clients"] if c["clientId"] == sys.argv[2]))
PY
}

# De cada línea de log en JSON (las de M7 y las de M8), solo el mensaje.
solo_mensajes() {
  python3 -c '
import json, sys
for linea in sys.stdin:
    try:
        datos = json.loads(linea)
    except ValueError:
        continue
    print(datos.get("mensaje") or datos.get("Message") or "")
'
}

# Espera hasta que la URL responda, como mucho $2 segundos.
esperar_url() {
  local url="$1" limite="$2" pasaron=0
  until python3 -c 'import sys, urllib.request; urllib.request.urlopen(sys.argv[1], timeout=3)' "$url" 2>/dev/null; do
    pasaron=$((pasaron + 3))
    [ "$pasaron" -ge "$limite" ] && return 1
    sleep 3
  done
}

# Espera hasta que el contenedor de M8 esté sano, como mucho $1 segundos.
esperar_m8() {
  local limite="$1" pasaron=0 estado
  while true; do
    estado="$(docker inspect -f '{{.State.Health.Status}}' "$CONTENEDOR_M8" 2>/dev/null || echo ausente)"
    [ "$estado" = "healthy" ] && return 0
    pasaron=$((pasaron + 5))
    [ "$pasaron" -ge "$limite" ] && return 1
    sleep 5
  done
}

revisar_requisitos() {
  for programa in docker git python3; do
    command -v "$programa" >/dev/null || falla "Falta $programa."
  done
  docker compose version >/dev/null 2>&1 || falla "Falta docker compose."
  [ -f "$RAIZ/.env" ] || falla "Falta el .env de M7: copiá .env.example como .env y completá las claves (README)."
  [ -f "$REALM" ] || falla "Falta la carpeta contratos: corré git submodule update --init."
}

levantar() {
  revisar_requisitos

  paso "1/4 Levantando M7 con el aviso a M8 prendido"
  export AVISAR_A_M8=true
  export M8_URL=http://host.docker.internal:8088
  export M8_CLIENT_ID=grupo-06
  M8_CLIENT_SECRET="$(clave_de grupo-06)"
  export M8_CLIENT_SECRET
  m7 up -d $ARMAR

  paso "2/4 Esperando a Keycloak (hasta 3 minutos)"
  esperar_url "$KEYCLOAK" 180 || falla "Keycloak no respondió en $KEYCLOAK. Mirá: docker compose logs keycloak"
  echo "Keycloak listo."

  paso "3/4 Preparando el M8 del Grupo 7 en $CARPETA_M8"
  if [ ! -d "$CARPETA_M8/.git" ]; then
    git clone "$REPO_M8" "$CARPETA_M8"
  else
    echo "Ya estaba bajado: se usa como está."
  fi
  # Su RabbitMQ a 5673 y 15673. Solo en esta copia: el repo del Grupo 7 no cambia.
  sed -i.antes 's/"5672:5672"/"5673:5672"/; s/"15672:15672"/"15673:15672"/' "$CARPETA_M8/docker-compose.yml"
  rm -f "$CARPETA_M8/docker-compose.yml.antes"
  grep -q '"5673:5672"' "$CARPETA_M8/docker-compose.yml" \
    || falla "No se pudo mover el RabbitMQ del Grupo 7 al puerto 5673: revisá $CARPETA_M8/docker-compose.yml"
  if [ ! -f "$CARPETA_M8/.env" ]; then
    cat >"$CARPETA_M8/.env" <<'EOF'
POSTGRES_DB=m8_soporte_db
POSTGRES_USER=postgres
POSTGRES_PASSWORD=clave-m8-local
POSTGRES_PORT=5433
RABBITMQ_USER=m8
RABBITMQ_PASSWORD=clave-m8-local
API_PORT=8088
EOF
    echo "Se creó $CARPETA_M8/.env (claves solo para esta computadora)."
  fi

  paso "4/4 Levantando M8 (la primera vez tarda unos 10 minutos)"
  m8 up -d $ARMAR
  esperar_m8 300 || falla "M8 no quedó sano en 5 minutos. Mirá: docker logs $CONTENEDOR_M8"

  printf '\nListo: M7 en http://localhost:8000/docs y M8 en http://localhost:8088\n'
}

probar() {
  [ "$(docker inspect -f '{{.State.Health.Status}}' "$CONTENEDOR_M8" 2>/dev/null || true)" = "healthy" ] \
    || falla "M8 no está levantado. Corré primero: ./integracion/con-m8-grupo7.sh levantar"
  local desde
  desde="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

  paso "Un pago de un viaje y un reembolso (simular.py hace de M6)"
  python3 "$RAIZ/m7-pantalla/demo/simular.py" pago
  python3 "$RAIZ/m7-pantalla/demo/simular.py" reembolso
  sleep 5

  paso "Lo que anotó M7"
  local log_m7
  log_m7="$(m7 logs --no-log-prefix --since "$desde" m7-api 2>/dev/null | grep avisos_m8 | solo_mensajes || true)"
  echo "${log_m7:-(nada)}"

  paso "Lo que anotó M8 (Grupo 7)"
  local log_m8
  log_m8="$(docker logs --since "$desde" "$CONTENEDOR_M8" 2>&1 | grep -E 'de M7|Comprobante .* generado' | solo_mensajes || true)"
  echo "${log_m8:-(nada)}"

  paso "Los comprobantes que tiene M8"
  python3 - "$KEYCLOAK" "$(clave_de grupo-07)" <<'PY'
import json, sys, urllib.parse, urllib.request
keycloak, clave = sys.argv[1], sys.argv[2]
# El cliente grupo-07 hace de operador en el compose del Grupo 7 (solo en local).
datos = urllib.parse.urlencode({"grant_type": "client_credentials", "client_id": "grupo-07", "client_secret": clave}).encode()
token = json.load(urllib.request.urlopen(keycloak + "/protocol/openid-connect/token", datos, timeout=10))["access_token"]
pedido = urllib.request.Request("http://localhost:8088/api/v1/comprobantes", headers={"Authorization": "Bearer " + token})
for c in json.load(urllib.request.urlopen(pedido, timeout=10))["items"]:
    print(f"{c['motivo']:<10} ${c['importe']['monto']:>9.2f}  pago {c['pagoId']}  {c['estado']}")
PY

  local recibidos
  recibidos="$(printf '%s\n' "$log_m7" | grep -c 'M8 recibió el aviso' || true)"
  if [ "$recibidos" -ge 2 ]; then
    printf '\nFuncionó: M8 recibió los %s avisos de M7.\n' "$recibidos"
  else
    falla "M8 no recibió los avisos. Mirá la tabla \"Si algo falla\" de docs/integracion-m8-grupo7.md"
  fi
}

apagar() {
  paso "Apagando M8 (Grupo 7)"
  if [ -d "$CARPETA_M8" ]; then m8 down; else echo "No está bajado: nada que apagar."; fi
  paso "M7 vuelve a lo que dice su .env"
  (cd "$RAIZ" && docker compose up -d)
}

ARMAR="--build"
ACCION="todo"
for argumento in "$@"; do
  case "$argumento" in
    --sin-armar) ARMAR="" ;;
    levantar | probar | apagar | todo) ACCION="$argumento" ;;
    *) falla "No conozco \"$argumento\". Uso: $0 [levantar|probar|apagar] [--sin-armar]" ;;
  esac
done

case "$ACCION" in
  todo) levantar && probar ;;
  levantar) levantar ;;
  probar) probar ;;
  apagar) apagar ;;
esac
