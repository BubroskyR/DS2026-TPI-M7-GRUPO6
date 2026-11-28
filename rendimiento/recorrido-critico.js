// Prueba de carga del recorrido crítico de M7 (RNF-16), con k6.
//
// Mide las dos cosas de M7 que están en el camino de cada viaje:
// - la estimación, que piden M5 y M9 antes de confirmar el viaje;
// - el cobro del viaje terminado: la tarifa final y el pago.
//
// Las metas están en `thresholds`: si no se cumplen, k6 termina con error.
// Cómo correrla y los resultados: rendimiento/README.md.

import http from 'k6/http';
import { check } from 'k6';

const M7 = __ENV.M7_URL || 'http://localhost:8000';
// Con AUTH_DISABLED=true no hace falta token.
const TOKEN = __ENV.TOKEN;

export const options = {
  scenarios: {
    // 20 módulos o usuarios pidiendo a la vez, durante 1 minuto.
    recorrido: { executor: 'constant-vus', vus: 20, duration: '1m' },
  },
  thresholds: {
    // Metas de M7 (RNF-16).
    'http_req_duration{paso:estimacion}': ['p(95)<300'],
    'http_req_duration{paso:tarifa_final}': ['p(95)<500'],
    'http_req_duration{paso:pago}': ['p(95)<500'],
    http_req_failed: ['rate<0.01'],
  },
};

function encabezados(extra = {}) {
  const base = { 'Content-Type': 'application/json', ...extra };
  return TOKEN ? { ...base, Authorization: `Bearer ${TOKEN}` } : base;
}

function nuevoId() {
  return 'xxxxxxxx-xxxx-4xxx-8xxx-xxxxxxxxxxxx'.replace(/x/g, () =>
    Math.floor(Math.random() * 16).toString(16),
  );
}

// Una sola vez, antes de empezar: la regla de tarifa de auto.
export function setup() {
  const regla = {
    tipo_vehiculo: 'auto',
    tarifa_base: 500,
    precio_por_km: 150,
    precio_por_minuto: 20,
    tarifa_minima: 1000,
    cargo_cancelacion: 800,
  };
  const respuesta = http.post(`${M7}/api/v1/tarifas/reglas`, JSON.stringify(regla), {
    headers: encabezados(),
  });
  check(respuesta, { 'regla creada': (r) => r.status === 201 });
}

export default function () {
  const estimacion = http.post(
    `${M7}/api/v1/tarifas/estimaciones`,
    JSON.stringify({ tipo_vehiculo: 'auto', distancia_km: 8.2, duracion_estimada_min: 18 }),
    { headers: encabezados(), tags: { paso: 'estimacion' } },
  );
  check(estimacion, { 'estimación 200': (r) => r.status === 200 });

  const viaje = nuevoId();
  const tarifa = http.post(
    `${M7}/api/v1/tarifas/viajes/${viaje}/tarifa-final`,
    JSON.stringify({ tipo_vehiculo: 'auto', distancia_real_km: 8.2, duracion_real_min: 18 }),
    { headers: encabezados(), tags: { paso: 'tarifa_final' } },
  );
  check(tarifa, { 'tarifa final 201': (r) => r.status === 201 });

  const pago = http.post(
    `${M7}/api/v1/pagos`,
    JSON.stringify({
      viaje_id: viaje,
      cliente_id: nuevoId(),
      beneficiario_id: nuevoId(),
      monto: 2090,
      metodo: 'efectivo',
    }),
    { headers: encabezados({ 'Idempotency-Key': nuevoId() }), tags: { paso: 'pago' } },
  );
  check(pago, { 'pago 201': (r) => r.status === 201 });
}
