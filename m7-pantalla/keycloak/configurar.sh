#!/bin/sh
# Agrega al Keycloak LOCAL (el de docker-compose.yml) lo que la pantalla del
# cliente necesita y que el realm de la cátedra (ds-2026-realm) todavía no tiene:
#
# 1. Los permisos (scopes) de M7 del contrato, con el mismo formato que los del
#    realm: cada uno copia los roles de la persona en el claim "roles".
# 2. Los roles de las personas: CLIENTE, CONDUCTOR y OPERADOR (RF-1.3).
# 3. El cliente "m7-pantalla", público, para iniciar sesión desde el navegador
#    (los clientes grupo-XX del realm tienen clave, y un navegador no puede
#    guardar una clave).
# 4. El cliente "m7-demo", con clave, que hace de M6 y de operador en la demo:
#    registra pagos y genera liquidaciones (m7-pantalla/demo/simular.py).
# 5. Dos usuarios de prueba: cliente-prueba (CLIENTE) y conductor-prueba
#    (CONDUCTOR), con la clave CLAVE_USUARIOS_PRUEBA del .env.
#
# No cambia el archivo del realm de la cátedra: lo agrega en el Keycloak que ya
# está andando. Si algo ya existe, lo deja como está, así se puede correr cada
# vez que se levanta docker compose. Es lo que le pedimos a la cátedra que
# agregue al realm; cuando lo haga, este script deja de hacer falta.
#
# Lo corre el servicio keycloak-pantalla de docker-compose.yml.
set -eu

KCADM="${KCADM:-/opt/keycloak/bin/kcadm.sh}"
KEYCLOAK_URL="${KEYCLOAK_URL:-http://keycloak:8080}"
REALM="${REALM:-ds-2026-realm}"
PANTALLA_URL="${PANTALLA_URL:-http://localhost:3000}"
CONFIG=/tmp/kcadm.config

kc() {
  "$KCADM" "$@" --config "$CONFIG"
}

# Keycloak tarda en arrancar: se espera hasta poder entrar como admin.
intentos=0
until kc config credentials --server "$KEYCLOAK_URL" --realm master \
  --user admin --password "$KEYCLOAK_ADMIN_PASSWORD" >/dev/null 2>&1; do
  intentos=$((intentos + 1))
  if [ "$intentos" -ge 60 ]; then
    echo "Keycloak no respondió en 3 minutos." >&2
    exit 1
  fi
  echo "Esperando a Keycloak..."
  sleep 3
done
echo "Conectado a Keycloak en $KEYCLOAK_URL"

# ---- 1. Permisos de M7 ----
existe_permiso() {
  lista=$(kc get client-scopes -r "$REALM" --fields name --format csv --noquotes)
  for nombre in $lista; do
    [ "$nombre" = "$1" ] && return 0
  done
  return 1
}

for permiso in tarifas:read tarifas:write pagos:read pagos:write liquidaciones:read liquidaciones:write; do
  if existe_permiso "$permiso"; then
    echo "El permiso $permiso ya existe"
    continue
  fi
  kc create client-scopes -r "$REALM" -f - <<EOF
{
  "name": "$permiso",
  "description": "Permiso de M7 (Tarifas, Pagos y Liquidaciones)",
  "protocol": "openid-connect",
  "attributes": { "include.in.token.scope": "true", "display.on.consent.screen": "true" },
  "protocolMappers": [
    {
      "name": "realm roles mapper $permiso",
      "protocol": "openid-connect",
      "protocolMapper": "oidc-usermodel-realm-role-mapper",
      "consentRequired": false,
      "config": {
        "claim.name": "roles",
        "jsonType.label": "String",
        "multivalued": "true",
        "userinfo.token.claim": "true",
        "id.token.claim": "true",
        "access.token.claim": "true"
      }
    }
  ]
}
EOF
  echo "Permiso $permiso creado"
done

# ---- 2. Roles de las personas ----
for rol in CLIENTE CONDUCTOR OPERADOR; do
  if kc get "roles/$rol" -r "$REALM" >/dev/null 2>&1; then
    echo "El rol $rol ya existe"
  else
    kc create roles -r "$REALM" -s "name=$rol"
    echo "Rol $rol creado"
  fi
done

# ---- 3 y 4. Clientes ----
id_del_cliente() {
  kc get clients -r "$REALM" -q "clientId=$1" --fields id --format csv --noquotes
}

# Copia en el token el usuario y el nombre de la persona. El realm de la
# cátedra no tiene el scope "profile", que es el que suele hacerlo.
mapeo_de_usuario() {
  cat <<EOF
    {
      "name": "$1",
      "protocol": "openid-connect",
      "protocolMapper": "oidc-usermodel-property-mapper",
      "config": {
        "user.attribute": "$2",
        "claim.name": "$1",
        "jsonType.label": "String",
        "id.token.claim": "true",
        "access.token.claim": "true",
        "userinfo.token.claim": "true"
      }
    }
EOF
}

if [ -n "$(id_del_cliente m7-pantalla)" ]; then
  echo "El cliente m7-pantalla ya existe"
else
  kc create clients -r "$REALM" -f - <<EOF
{
  "clientId": "m7-pantalla",
  "name": "Pantalla del cliente de M7 (solo en local)",
  "enabled": true,
  "publicClient": true,
  "standardFlowEnabled": true,
  "directAccessGrantsEnabled": false,
  "serviceAccountsEnabled": false,
  "redirectUris": ["$PANTALLA_URL/*"],
  "webOrigins": ["$PANTALLA_URL"],
  "attributes": {
    "pkce.code.challenge.method": "S256",
    "post.logout.redirect.uris": "$PANTALLA_URL/*"
  },
  "defaultClientScopes": ["pagos:read", "pagos:write", "liquidaciones:read"],
  "protocolMappers": [
$(mapeo_de_usuario preferred_username username),
$(mapeo_de_usuario given_name firstName),
$(mapeo_de_usuario family_name lastName)
  ]
}
EOF
  echo "Cliente m7-pantalla creado"
fi

if [ -n "$(id_del_cliente m7-demo)" ]; then
  echo "El cliente m7-demo ya existe"
else
  kc create clients -r "$REALM" -f - <<EOF
{
  "clientId": "m7-demo",
  "name": "Hace de M6 y de operador en la demo de la pantalla (solo en local)",
  "enabled": true,
  "publicClient": false,
  "clientAuthenticatorType": "client-secret",
  "standardFlowEnabled": false,
  "directAccessGrantsEnabled": false,
  "serviceAccountsEnabled": true,
  "defaultClientScopes": ["tarifas:read", "tarifas:write", "pagos:read", "pagos:write", "liquidaciones:read", "liquidaciones:write"]
}
EOF
  echo "Cliente m7-demo creado"
fi

# ---- 5. Usuarios de prueba ----
crear_usuario() {
  usuario=$1
  rol=$2
  nombre=$3
  id=$(kc get users -r "$REALM" -q "username=$usuario" -q exact=true --fields id --format csv --noquotes)
  if [ -n "$id" ]; then
    echo "El usuario $usuario ya existe"
    return 0
  fi
  kc create users -r "$REALM" -s "username=$usuario" -s enabled=true -s emailVerified=true \
    -s "firstName=$nombre" -s lastName=Prueba -s "email=$usuario@m7.local"
  kc set-password -r "$REALM" --username "$usuario" --new-password "$CLAVE_USUARIOS_PRUEBA"
  kc add-roles -r "$REALM" --uusername "$usuario" --rolename "$rol"
  echo "Usuario $usuario creado, con el rol $rol"
}

crear_usuario cliente-prueba CLIENTE Ana
crear_usuario conductor-prueba CONDUCTOR Bruno

echo "Listo: la pantalla está en $PANTALLA_URL"
