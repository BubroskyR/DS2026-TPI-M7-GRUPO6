import keycloak from "../keycloak";
import { esCliente, esConductor, misRoles } from "./sesion";

test("los roles salen de realm_access y de roles, en mayúsculas y sin repetir", () => {
  const antes = keycloak.tokenParsed;
  keycloak.tokenParsed = { realm_access: { roles: ["cliente"] }, roles: ["CLIENTE", "CLIENTE", "offline_access"] };
  try {
    expect(misRoles()).toEqual(["CLIENTE", "OFFLINE_ACCESS"]);
    expect(esCliente()).toBe(true);
    expect(esConductor()).toBe(false);
  } finally {
    keycloak.tokenParsed = antes;
  }
});
