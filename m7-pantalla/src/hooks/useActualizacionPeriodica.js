import { useEffect, useRef, useState } from "react";

// Mientras `activa` sea true, llama a `actualizar` cada `milisegundos`. La usa
// la espera de la RNF-15: mientras un pago está pendiente, la pantalla le
// vuelve a preguntar a M7 sola, sin que la persona tenga que recargar.
export function useActualizacionPeriodica(activa, actualizar, milisegundos = 5000) {
  useEffect(() => {
    if (!activa) return undefined;
    const reloj = setInterval(actualizar, milisegundos);
    return () => clearInterval(reloj);
  }, [activa, actualizar, milisegundos]);
}

// Devuelve los pagos que estaban pendientes en la carga anterior y ya no lo
// están: así la pantalla avisa "Se aprobó tu pago" o "Se rechazó tu pago"
// apenas la pasarela le contesta a M7.
export function usePagosQueSeResolvieron(pagos) {
  const anteriores = useRef(new Map());
  const [resueltos, setResueltos] = useState([]);

  useEffect(() => {
    if (!pagos) return;
    const recienResueltos = pagos.filter(
      (pago) => anteriores.current.get(pago.id) === "pendiente" && pago.estado !== "pendiente"
    );
    anteriores.current = new Map(pagos.map((pago) => [pago.id, pago.estado]));
    if (recienResueltos.length > 0) setResueltos(recienResueltos);
  }, [pagos]);

  return resueltos;
}
