import { useCallback, useState } from "react";
import { explicarError } from "../services/errores";

// Lleva la cuenta de un cambio que la persona le pide a M7 (guardar, elegir,
// dar de baja), con los estados de la RNF-15:
// - "enviando": espera, con el botón deshabilitado para no mandarlo dos veces.
// - "hecho": confirmación, con `mensaje`.
// - "cancelado": la persona se arrepintió, con `mensaje`.
// - "error": rechazo o error, con `error` (ver services/errores.js).
export function useEnvio() {
  const [estado, setEstado] = useState({ fase: "quieto" });

  // Devuelve true si salió bien. `opciones` va a explicarError.
  const enviar = useCallback(async (accion, mensajeSiSaleBien, opciones) => {
    setEstado({ fase: "enviando" });
    try {
      await accion();
      setEstado({ fase: "hecho", mensaje: mensajeSiSaleBien });
      return true;
    } catch (e) {
      setEstado({ fase: "error", error: explicarError(e, opciones) });
      return false;
    }
  }, []);

  const cancelar = useCallback((mensaje) => setEstado({ fase: "cancelado", mensaje }), []);
  const limpiar = useCallback(() => setEstado({ fase: "quieto" }), []);

  return { ...estado, enviando: estado.fase === "enviando", enviar, cancelar, limpiar };
}
