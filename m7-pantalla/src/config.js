// Dónde están Keycloak (M1) y M7. Se leen de las variables REACT_APP_* cuando
// se construye la pantalla (npm start o npm run build). Sin variables, se usan
// las de docker-compose.yml en la computadora de cada uno.
export const KEYCLOAK_URL = process.env.REACT_APP_KEYCLOAK_URL || "http://localhost:8080/";
export const KEYCLOAK_REALM = process.env.REACT_APP_KEYCLOAK_REALM || "ds-2026-realm";
export const KEYCLOAK_CLIENT_ID = process.env.REACT_APP_KEYCLOAK_CLIENT_ID || "m7-pantalla";
export const M7_URL = process.env.REACT_APP_M7_URL || "http://localhost:8000";
