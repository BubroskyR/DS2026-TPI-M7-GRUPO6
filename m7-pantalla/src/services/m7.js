// Las rutas de M7 que usa la pantalla, con los nombres del contrato
// (contratos/contratos/m7_tarifas/openapi.yml). La pantalla no inventa
// nada: solo llama a lo que M7 ya tiene.
import api from "./api";
import { miId } from "./sesion";
import { tokenizar } from "./pasarelaSimulada";

// ---- Medios de pago del cliente (RF-7.2) ----

// listarMediosPago: el predeterminado primero.
export async function listarMediosPago() {
  const { data } = await api.get("/api/v1/medios-pago", { params: { cliente_id: miId(), size: 100 } });
  return data;
}

// registrarMedioPago: con tarjeta o billetera, M7 recibe solo el token de la
// pasarela y los últimos 4 dígitos, nunca el número de la tarjeta (RNF-19).
export async function registrarMedioPago({ tipo, ultimos4, alias, predeterminado }) {
  const cuerpo = { cliente_id: miId(), tipo, predeterminado };
  if (alias) cuerpo.alias = alias;
  if (tipo !== "efectivo") {
    cuerpo.token_pasarela = tokenizar(tipo);
    if (tipo === "tarjeta") cuerpo.ultimos_4 = ultimos4;
  }
  const { data } = await api.post("/api/v1/medios-pago", cuerpo);
  return data;
}

// actualizarMedioPago: este pasa a ser el que M7 usa en los próximos cobros.
export async function elegirPredeterminado(medioId) {
  const { data } = await api.patch(`/api/v1/medios-pago/${medioId}`, { predeterminado: true });
  return data;
}

// eliminarMedioPago: M7 lo da de baja; los pagos ya hechos no cambian.
export async function darDeBaja(medioId) {
  await api.delete(`/api/v1/medios-pago/${medioId}`);
}

// ---- Pagos del cliente (RF-7.2 a RF-7.7) ----

export const PAGOS_POR_PAGINA = 10;

// listarPagos: solo los del cliente que inició sesión.
export async function listarPagos({ page = 0, estado } = {}) {
  const params = { cliente_id: miId(), page, size: PAGOS_POR_PAGINA };
  if (estado) params.estado = estado;
  const { data } = await api.get("/api/v1/pagos", { params });
  return data;
}

export async function obtenerPago(pagoId) {
  const { data } = await api.get(`/api/v1/pagos/${pagoId}`);
  return data;
}

// listarMovimientos: el historial del pago, del más antiguo al más nuevo (RF-7.7).
export async function listarMovimientos(pagoId) {
  const { data } = await api.get(`/api/v1/pagos/${pagoId}/movimientos`, { params: { size: 100 } });
  return data;
}

export async function listarReembolsos(pagoId) {
  const { data } = await api.get(`/api/v1/pagos/${pagoId}/reembolsos`, { params: { size: 100 } });
  return data;
}

// ---- Liquidaciones del conductor (RF-7.8) ----

export async function obtenerSaldo() {
  const { data } = await api.get(`/api/v1/liquidaciones/saldos/${miId()}`);
  return data;
}

export async function listarLiquidaciones({ page = 0 } = {}) {
  const params = { beneficiario_id: miId(), page, size: PAGOS_POR_PAGINA };
  const { data } = await api.get("/api/v1/liquidaciones", { params });
  return data;
}
