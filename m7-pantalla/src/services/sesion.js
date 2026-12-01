// Quién está usando la pantalla, según su token de Keycloak.
import keycloak from "../keycloak";

// El `sub` del token: para M7 es el cliente_id del cliente y el beneficiario_id del conductor.
export function miId() {
  return keycloak.tokenParsed?.sub;
}

// El nombre para el saludo.
export function miNombre() {
  const datos = keycloak.tokenParsed || {};
  return datos.given_name || datos.preferred_username || "";
}

// Los roles de la persona (CLIENTE, CONDUCTOR, OPERADOR). Como M7, los busca en
// realm_access.roles y en `roles`, donde los copia el realm de la cátedra (cada
// permiso los copia otra vez: por eso se sacan los repetidos).
export function misRoles() {
  const datos = keycloak.tokenParsed || {};
  const roles = [...(datos.realm_access?.roles || []), ...(Array.isArray(datos.roles) ? datos.roles : [])];
  return [...new Set(roles.map((rol) => String(rol).toUpperCase()))];
}

export function esCliente() {
  return misRoles().includes("CLIENTE");
}

export function esConductor() {
  return misRoles().includes("CONDUCTOR");
}

export function cerrarSesion() {
  keycloak.logout({ redirectUri: window.location.origin });
}

export function iniciarSesion() {
  keycloak.login();
}
