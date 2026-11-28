import { useEffect, useRef } from "react";

// Un aviso para cada estado de la RNF-15. Cada uno tiene su color, su ícono y
// su título, así no depende solo del color. Los lectores de pantalla lo leen
// apenas aparece: role="alert" para lo urgente y role="status" para el resto.
//
// tipo: "espera", "confirmacion", "rechazo", "cancelacion", "error" o "sesion".
const ICONOS = {
  confirmacion: "✓",
  rechazo: "✕",
  cancelacion: "↩",
  error: "!",
  sesion: "!",
};

export default function Aviso({ tipo, titulo, children, acciones, mostrar = false }) {
  const urgente = tipo === "error" || tipo === "rechazo" || tipo === "sesion";
  const caja = useRef(null);

  // Con mostrar, el aviso se desplaza a la vista: en el celular, el resultado
  // de una acción puede quedar fuera de la pantalla.
  useEffect(() => {
    if (mostrar) caja.current?.scrollIntoView?.({ behavior: "smooth", block: "nearest" });
  }, [mostrar, titulo]);

  return (
    <div ref={caja} className={`aviso aviso-${tipo}`} role={urgente ? "alert" : "status"}>
      <span className="aviso-icono" aria-hidden="true">
        {tipo === "espera" ? <span className="girando" /> : ICONOS[tipo]}
      </span>
      <div className="aviso-texto">
        <p className="aviso-titulo">{titulo}</p>
        {children}
        {acciones && <div className="botones">{acciones}</div>}
      </div>
    </div>
  );
}
