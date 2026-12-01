import { useEffect, useId, useRef } from "react";

// Pide confirmación antes de algo que no se deshace, como dar de baja un medio
// de pago (la cancelación de la RNF-15: la persona puede arrepentirse). El foco
// va a "Cancelar", la opción que no cambia nada.
export default function Confirmar({ pregunta, detalle, textoSi, textoEnviando, enviando, alConfirmar, alCancelar }) {
  const titulo = useId();
  const botonCancelar = useRef(null);

  useEffect(() => {
    botonCancelar.current?.focus();
  }, []);

  return (
    <div className="confirmar" role="alertdialog" aria-labelledby={titulo}>
      <p id={titulo} className="aviso-titulo">
        {pregunta}
      </p>
      {detalle && <p>{detalle}</p>}
      <div className="botones">
        <button type="button" className="boton peligro" onClick={alConfirmar} disabled={enviando}>
          {enviando ? textoEnviando : textoSi}
        </button>
        <button type="button" ref={botonCancelar} className="boton secundario" onClick={alCancelar} disabled={enviando}>
          Cancelar
        </button>
      </div>
    </div>
  );
}
