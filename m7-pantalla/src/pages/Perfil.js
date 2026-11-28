import { useState } from "react";
import keycloak from "../keycloak";
import { miId, misRoles } from "../services/sesion";

// Como el Profile del ejemplo de la cátedra: quién inició sesión y con qué roles.
export default function Perfil() {
  const datos = keycloak.tokenParsed || {};
  const [copiado, setCopiado] = useState(false);
  const roles = misRoles().filter((rol) => ["CLIENTE", "CONDUCTOR", "OPERADOR"].includes(rol));

  async function copiar() {
    try {
      await navigator.clipboard.writeText(miId());
      setCopiado(true);
    } catch {
      setCopiado(false);
    }
  }

  return (
    <section>
      <h1>Mi perfil</h1>
      <div className="tarjeta">
        <dl className="datos">
          <dt>Usuario</dt>
          <dd>{datos.preferred_username || "—"}</dd>
          <dt>Nombre</dt>
          <dd>{[datos.given_name, datos.family_name].filter(Boolean).join(" ") || "—"}</dd>
          <dt>Roles</dt>
          <dd>{roles.length ? roles.join(", ") : "Ninguno de cliente, conductor u operador"}</dd>
          <dt>Tu identificador</dt>
          <dd>
            <code>{miId()}</code>{" "}
            <button type="button" className="boton secundario chico" onClick={copiar}>
              {copiado ? "Copiado" : "Copiar"}
            </button>
          </dd>
        </dl>
        <p className="tenue">
          Con este identificador te reconocen los demás módulos: es tu cliente_id en los pagos y tu
          beneficiario_id en las liquidaciones.
        </p>
      </div>
    </section>
  );
}
