import Aviso from "./Aviso";
import { iniciarSesion } from "../services/sesion";

// Muestra un error ya explicado (services/errores.js) con la salida que tiene:
// reintentar, esperar el reintento automático o volver a iniciar sesión.
export default function AvisoDeError({ error, alReintentar, segundos = 0, reintentando = false, mostrar }) {
  let acciones = null;
  if (error.iniciarSesion) {
    acciones = (
      <button type="button" className="boton" onClick={iniciarSesion}>
        Volver a iniciar sesión
      </button>
    );
  } else if (error.reintentar && alReintentar) {
    acciones = (
      <button type="button" className="boton" onClick={alReintentar} disabled={reintentando}>
        {reintentando ? "Reintentando…" : "Reintentar ahora"}
      </button>
    );
  }

  return (
    <Aviso tipo={error.tipo} titulo={error.titulo} acciones={acciones} mostrar={mostrar}>
      {error.detalle && <p>{error.detalle}</p>}
      {segundos > 0 && !reintentando && <p>Lo volvemos a intentar en {segundos} s.</p>}
      {error.tecnico && <p className="tenue">Detalle: {error.tecnico}</p>}
      {error.codigo && (
        <p className="tenue">
          Código para soporte: <code>{error.codigo}</code>
        </p>
      )}
    </Aviso>
  );
}
