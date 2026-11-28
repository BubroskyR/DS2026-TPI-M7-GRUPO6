// Como el index.js del ejemplo de la cátedra: primero se inicia sesión en
// Keycloak (M1) y después se dibuja la pantalla. Además muestra la espera
// mientras Keycloak contesta, y un error con "Reintentar" si no contesta.
import ReactDOM from "react-dom/client";
import App from "./App";
import Aviso from "./components/Aviso";
import keycloak from "./keycloak";
import "./App.css";

const root = ReactDOM.createRoot(document.getElementById("root"));

root.render(
  <main>
    <Aviso tipo="espera" titulo="Conectando con el inicio de sesión…" />
  </main>
);

keycloak
  .init({ onLoad: "login-required", checkLoginIframe: false, pkceMethod: "S256" })
  .then((authenticated) => {
    if (authenticated) {
      root.render(<App />);
    } else {
      keycloak.login();
    }
  })
  .catch(() => {
    root.render(
      <main>
        <Aviso
          tipo="error"
          titulo="No pudimos conectarnos con el inicio de sesión"
          acciones={
            <button type="button" className="boton" onClick={() => window.location.reload()}>
              Reintentar
            </button>
          }
        >
          <p>Keycloak no responde. Revisá tu conexión y volvé a intentarlo en unos segundos.</p>
        </Aviso>
      </main>
    );
  });
