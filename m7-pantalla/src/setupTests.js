// Se corre antes de cada archivo de pruebas (npm test).
import "@testing-library/jest-dom";
import { TextDecoder, TextEncoder } from "util";

// react-router los usa y el navegador de las pruebas (jsdom) no los trae.
Object.assign(global, { TextDecoder, TextEncoder });

// Las pruebas no hablan con Keycloak: usan una sesión de mentira de un cliente.
jest.mock("./keycloak", () => ({
  __esModule: true,
  default: {
    authenticated: true,
    token: "token-de-prueba",
    tokenParsed: {
      sub: "11111111-1111-1111-1111-111111111111",
      preferred_username: "cliente-prueba",
      given_name: "Ana",
      roles: ["CLIENTE", "default-roles-ds-2026-realm"],
    },
    login: () => {},
    logout: () => {},
    updateToken: () => Promise.resolve(true),
  },
}));
