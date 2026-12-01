// Como el App.js del ejemplo de la cátedra: un menú y una ruta por página.
// Las páginas de M7 piden haber iniciado sesión (PrivateRoute) y el rol de
// quien las usa.
import { BrowserRouter, Link, NavLink, Route, Routes } from "react-router-dom";
import PrivateRoute from "./components/PrivateRoute";
import DetallePago from "./pages/DetallePago";
import Inicio from "./pages/Inicio";
import Liquidaciones from "./pages/Liquidaciones";
import MediosDePago from "./pages/MediosDePago";
import MisPagos from "./pages/MisPagos";
import Perfil from "./pages/Perfil";
import { cerrarSesion, esCliente, esConductor } from "./services/sesion";

function App() {
  const cliente = esCliente();
  const conductor = esConductor();

  return (
    <BrowserRouter>
      <header className="encabezado">
        <div className="encabezado-contenido">
          <Link to="/" className="marca">
            M7 <span>Pagos</span>
          </Link>
          <nav className="menu" aria-label="Menú">
            {cliente && <NavLink to="/medios-de-pago">Medios de pago</NavLink>}
            {cliente && <NavLink to="/pagos">Mis pagos</NavLink>}
            {conductor && <NavLink to="/liquidaciones">Liquidaciones</NavLink>}
            <NavLink to="/perfil">Mi perfil</NavLink>
          </nav>
          <button type="button" className="boton salir" onClick={cerrarSesion}>
            Salir
          </button>
        </div>
      </header>

      <main>
        <Routes>
          <Route path="/" element={<Inicio />} />
          <Route path="/medios-de-pago" element={<PrivateRoute rol="CLIENTE"><MediosDePago /></PrivateRoute>} />
          <Route path="/pagos" element={<PrivateRoute rol="CLIENTE"><MisPagos /></PrivateRoute>} />
          <Route path="/pagos/:pagoId" element={<PrivateRoute rol="CLIENTE"><DetallePago /></PrivateRoute>} />
          <Route path="/liquidaciones" element={<PrivateRoute rol="CONDUCTOR"><Liquidaciones /></PrivateRoute>} />
          <Route path="/perfil" element={<PrivateRoute><Perfil /></PrivateRoute>} />
          <Route path="*" element={<NoExiste />} />
        </Routes>
      </main>
    </BrowserRouter>
  );
}

function NoExiste() {
  return (
    <section>
      <h1>Esta página no existe</h1>
      <p>
        <Link to="/">Volver al inicio</Link>
      </p>
    </section>
  );
}

export default App;
