import { useCallback, useEffect, useRef, useState } from "react";
import { explicarError } from "../services/errores";

// Cuántas veces la pantalla reintenta sola antes de esperar a que toquen "Reintentar".
export const REINTENTOS_AUTOMATICOS = 3;

// Carga datos de M7 y lleva la cuenta de tres estados de la RNF-15:
// - Espera: `cargando` es true mientras M7 no contesta.
// - Error: `error` dice qué pasó y qué hacer (ver services/errores.js).
// - Recuperación: si el error es pasajero (sin conexión, M7 caído), la carga
//   se reintenta sola en `segundos`, hasta REINTENTOS_AUTOMATICOS veces, y
//   también cuando vuelve la conexión. `recargar` la reintenta a mano.
//
// `cargar` es la función que pide los datos. Si depende de algo (la página,
// un id), tiene que venir de useCallback: cuando cambia, se vuelve a cargar.
export function useCarga(cargar) {
  const [datos, setDatos] = useState(null);
  const [error, setError] = useState(null);
  const [cargando, setCargando] = useState(true);
  const [segundos, setSegundos] = useState(0);
  const intentosAutomaticos = useRef(0);
  const reloj = useRef(null);
  // Cada carga lleva un número: si llega tarde la respuesta de una carga
  // anterior, se ignora para no pisar datos más nuevos.
  const ultimaCarga = useRef(0);

  const actualizar = useCallback(async () => {
    const numero = ++ultimaCarga.current;
    setCargando(true);
    try {
      const resultado = await cargar();
      if (numero !== ultimaCarga.current) return;
      setDatos(resultado);
      setError(null);
      intentosAutomaticos.current = 0;
    } catch (e) {
      if (numero !== ultimaCarga.current) return;
      setError(explicarError(e));
    } finally {
      if (numero === ultimaCarga.current) setCargando(false);
    }
  }, [cargar]);

  // Reintentar a mano: vuelve a dar los reintentos automáticos.
  const recargar = useCallback(() => {
    clearInterval(reloj.current);
    setSegundos(0);
    intentosAutomaticos.current = 0;
    return actualizar();
  }, [actualizar]);

  // Carga al entrar y cada vez que cambia lo que se pide.
  useEffect(() => {
    intentosAutomaticos.current = 0;
    actualizar();
  }, [actualizar]);

  // Reintento automático, con cuenta regresiva.
  useEffect(() => {
    if (!error?.automatico || intentosAutomaticos.current >= REINTENTOS_AUTOMATICOS) {
      return undefined;
    }
    let restantes = error.reintentarEn;
    setSegundos(restantes);
    reloj.current = setInterval(() => {
      restantes -= 1;
      setSegundos(restantes);
      if (restantes <= 0) {
        clearInterval(reloj.current);
        intentosAutomaticos.current += 1;
        actualizar();
      }
    }, 1000);
    return () => clearInterval(reloj.current);
  }, [error, actualizar]);

  // Si se cortó internet y vuelve, se reintenta enseguida.
  useEffect(() => {
    if (!error) return undefined;
    window.addEventListener("online", recargar);
    return () => window.removeEventListener("online", recargar);
  }, [error, recargar]);

  return { datos, error, cargando, segundos, recargar, actualizar };
}
