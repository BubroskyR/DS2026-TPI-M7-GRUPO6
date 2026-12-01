// Cómo se muestran los importes y las fechas, en castellano de Argentina.

const PESOS = new Intl.NumberFormat("es-AR", { style: "currency", currency: "ARS" });

// M7 manda los importes como números (2090.5): se muestran "$ 2.090,50".
export function pesos(importe) {
  return PESOS.format(Number(importe || 0));
}

// "2026-11-28T20:25:00Z" -> "28/11/2026, 17:25" (en la hora de la computadora).
export function fechaYHora(texto) {
  return new Date(texto).toLocaleString("es-AR", { dateStyle: "short", timeStyle: "short" });
}

// "2026-11-01" -> "01/11/2026". Las fechas sin hora se leen tal cual, sin
// pasar por la zona horaria (si no, el 1 de noviembre se vería 31 de octubre).
export function fecha(texto) {
  const [anio, mes, dia] = String(texto).split("-");
  return `${dia}/${mes}/${anio}`;
}

export const NOMBRE_DEL_METODO = {
  tarjeta: "Tarjeta",
  billetera_virtual: "Billetera virtual",
  efectivo: "Efectivo",
};

export const NOMBRE_DEL_CONCEPTO = {
  viaje: "Viaje",
  cargo_cancelacion: "Cargo por cancelación",
};
