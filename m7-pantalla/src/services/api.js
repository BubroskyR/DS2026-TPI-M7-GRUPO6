// Igual que el ejemplo de la cátedra (stock-ui/src/services/axiosConfig.js):
// antes de cada llamada a M7, renueva el token si le faltan menos de 30
// segundos y lo manda en Authorization: Bearer <token>.
import axios from "axios";
import keycloak from "../keycloak";
import { M7_URL } from "../config";

const api = axios.create({
  baseURL: M7_URL,
  // Si M7 no contesta en 10 segundos, la pantalla deja de esperar y lo explica.
  timeout: 10000,
});

api.interceptors.request.use(async (config) => {
  try {
    await keycloak.updateToken(30); // refresca si falta <30s
  } catch {
    // Keycloak ya no renueva el token: la sesión venció.
    const error = new Error("La sesión venció");
    error.sesionVencida = true;
    throw error;
  }
  config.headers.Authorization = `Bearer ${keycloak.token}`;
  return config;
});

export default api;
