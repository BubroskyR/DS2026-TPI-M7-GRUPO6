// Como el PrivateRoute del ejemplo de la cátedra, y además revisa el rol:
// Mis pagos es para el CLIENTE y Mis liquidaciones para el CONDUCTOR (RF-1.3).
import keycloak from "../keycloak";
import Aviso from "./Aviso";
import { misRoles } from "../services/sesion";

const NOMBRE_DEL_ROL = { CLIENTE: "cliente", CONDUCTOR: "conductor" };

const PrivateRoute = ({ rol, children }) => {
  if (!keycloak.authenticated) {
    keycloak.login();
    return <Aviso tipo="espera" titulo="Te llevamos a iniciar sesión…" />;
  }
  if (rol && !misRoles().includes(rol)) {
    return (
      <Aviso tipo="error" titulo={`Esta parte es para quien tiene el rol de ${NOMBRE_DEL_ROL[rol] || rol}`}>
        <p>Tu usuario no lo tiene. En Mi perfil ves qué roles tenés.</p>
      </Aviso>
    );
  }
  return children;
};

export default PrivateRoute;
