// Traduce un error de una llamada a M7 en lo que la pantalla le muestra a la
// persona (RNF-15): qué pasó, qué puede hacer y si la pantalla reintenta sola.
//
// M7 responde los errores como problem+json: { type, title, status, detail }.
// Cada respuesta trae además el encabezado X-Request-Id (RNF-14): si la persona
// se lo pasa a soporte, con ese código se encuentra el error en los logs de M7.

const SEGUNDOS_PARA_REINTENTAR = 5;

// Lo que devuelve:
// - tipo: "error", "rechazo" o "sesion" (elige el color y el ícono del aviso).
// - titulo y detalle: el texto para la persona.
// - reintentar: true si tiene sentido volver a intentarlo.
// - automatico: true si la pantalla lo reintenta sola, sin que toquen nada.
// - reintentarEn: cuántos segundos esperar antes de reintentar.
// - iniciarSesion: true si hay que volver a iniciar sesión.
// - codigo: el X-Request-Id de la respuesta, si llegó.
//
// Con noRepetible: true (por ejemplo, al registrar un medio de pago, que M7
// no protege con Idempotency-Key), un error sin respuesta no se reintenta solo:
// puede que M7 lo haya guardado y que solo se haya perdido la respuesta.
export function explicarError(error, { noRepetible = false } = {}) {
  if (error?.sesionVencida) {
    return sesionVencida();
  }

  const respuesta = error?.response;
  if (!respuesta) {
    // No llegó ninguna respuesta: M7 no está, no hay internet o tardó demasiado.
    const tardo = error?.code === "ECONNABORTED" || error?.code === "ETIMEDOUT";
    return {
      tipo: "error",
      titulo: tardo ? "M7 tardó demasiado en responder" : "No pudimos conectarnos con M7",
      detalle: noRepetible
        ? "No sabemos si llegó a guardarse. Actualizamos la lista: si no aparece, volvé a intentarlo."
        : "Revisá tu conexión a internet. Lo volvemos a intentar en unos segundos.",
      reintentar: true,
      automatico: !noRepetible,
      reintentarEn: SEGUNDOS_PARA_REINTENTAR,
    };
  }

  const estado = respuesta.status;
  const problema = respuesta.data && typeof respuesta.data === "object" ? respuesta.data : {};
  const codigo = respuesta.headers?.["x-request-id"];

  if (estado === 401) {
    return { ...sesionVencida(), codigo };
  }
  if (estado === 403) {
    return {
      tipo: "error",
      titulo: "No tenés permiso para hacer esto",
      detalle: "Tu usuario no puede ver o cambiar estos datos. Si te parece un error, consultá con un operador.",
      codigo,
    };
  }
  if (estado === 404) {
    return {
      tipo: "error",
      titulo: "No lo encontramos",
      detalle: "Puede que ya no exista. Volvé a la lista y elegilo de nuevo.",
      codigo,
    };
  }
  if (estado === 400) {
    // El formato de los datos no es el que pide el contrato.
    return {
      tipo: "rechazo",
      titulo: "Hay datos para revisar",
      detalle: "Revisá lo que completaste y volvé a intentarlo.",
      tecnico: problema.detail,
      codigo,
    };
  }
  if (estado === 409 || estado === 422) {
    // Una regla de negocio de M7: el título ya lo explica en castellano.
    return {
      tipo: "rechazo",
      titulo: problema.title || "M7 no aceptó el pedido",
      detalle: problema.detail,
      codigo,
    };
  }
  if (estado === 503) {
    // M7 (o su base, o Keycloak) no está disponible por un rato. Retry-After
    // dice cuántos segundos esperar.
    const espera = Number(respuesta.headers?.["retry-after"]);
    return {
      tipo: "error",
      titulo: "M7 no está disponible en este momento",
      detalle: problema.detail || "Es algo de nuestro lado. Lo volvemos a intentar en unos segundos.",
      reintentar: true,
      automatico: !noRepetible,
      reintentarEn: Number.isFinite(espera) && espera > 0 ? espera : SEGUNDOS_PARA_REINTENTAR,
      codigo,
    };
  }
  return {
    tipo: "error",
    titulo: "Algo falló en M7",
    detalle: "No es por algo que hayas hecho. Probá de nuevo en un rato.",
    reintentar: true,
    codigo,
  };
}

function sesionVencida() {
  return {
    tipo: "sesion",
    titulo: "Tu sesión venció",
    detalle: "Volvé a iniciar sesión para seguir. Lo que ya guardaste no se pierde.",
    iniciarSesion: true,
  };
}
