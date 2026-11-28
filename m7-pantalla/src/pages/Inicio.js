import { Link } from "react-router-dom";
import Aviso from "../components/Aviso";
import { esCliente, esConductor, miNombre } from "../services/sesion";

export default function Inicio() {
  const nombre = miNombre();
  const cliente = esCliente();
  const conductor = esConductor();

  return (
    <section>
      <h1>Hola{nombre ? `, ${nombre}` : ""}</h1>
      <p className="bajada">Tus pagos, tus medios de pago y tus liquidaciones de los viajes.</p>

      {!cliente && !conductor && (
        <Aviso tipo="error" titulo="Tu usuario no tiene el rol de cliente ni de conductor">
          <p>Pedile a un operador que te lo asigne. En Mi perfil ves qué roles tenés.</p>
        </Aviso>
      )}

      <div className="grilla">
        {cliente && (
          <Link className="tarjeta acceso" to="/medios-de-pago">
            <h2>Mis medios de pago</h2>
            <p>Tus tarjetas y billeteras, y con cuál cobramos tus viajes.</p>
          </Link>
        )}
        {cliente && (
          <Link className="tarjeta acceso" to="/pagos">
            <h2>Mis pagos</h2>
            <p>Lo que pagaste por cada viaje, si se aprobó y lo que te devolvimos.</p>
          </Link>
        )}
        {conductor && (
          <Link className="tarjeta acceso" to="/liquidaciones">
            <h2>Mis liquidaciones</h2>
            <p>Lo que ganaste, lo que falta liquidar y lo que ya te transferimos.</p>
          </Link>
        )}
      </div>
    </section>
  );
}
