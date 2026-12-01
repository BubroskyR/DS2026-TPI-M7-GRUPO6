// Prueba de carga del recorrido crítico de M7 (RNF-16), con k6.
//
// Mide las dos cosas de M7 que están en el camino de cada viaje:
// - la estimación, que piden M5 y M9 antes de confirmar el viaje;
// - el cobro del viaje terminado: la tarifa final y el pago.
//
// Las metas están en `thresholds`: si no se cumplen, k6 termina con error.
// Se corre en 4 niveles de carga (A=50, B=100, C=500, D=1000 VUs); cómo
// correrla y los resultados: rendimiento/README.md y README.md ("DevOps").

import http from 'k6/http';
import { check } from 'k6';
import { uuidv4 } from 'https://jslib.k6.io/k6-utils/1.4.0/index.js';
import { textSummary } from 'https://jslib.k6.io/k6-summary/0.1.0/index.js';

const BASE_URL = __ENV.BASE_URL || __ENV.M7_URL || 'http://localhost:8000';
// Con AUTH_DISABLED=true no hace falta token.
const TOKEN = __ENV.TOKEN;
// Nivel de carga (A, B, C, D, ...) y VUs objetivo de ese nivel.
const VUS = parseInt(__ENV.VUS || '20', 10);
const NIVEL = __ENV.NIVEL || `${VUS}vus`;

export const options = {
  scenarios: {
    recorrido: {
      executor: 'ramping-vus',
      startVUs: 0,
      stages: [
        { duration: '30s', target: VUS },
        { duration: '1m', target: VUS },
        { duration: '15s', target: 0 },
      ],
    },
  },
  tags: { nivel: NIVEL },
  summaryTrendStats: ['avg', 'min', 'med', 'p(90)', 'p(95)', 'p(99)', 'max'],
  thresholds: {
    // Metas de M7 (RNF-16), por paso del recorrido.
    'http_req_duration{paso:estimacion}': ['p(95)<300'],
    'http_req_duration{paso:tarifa_final}': ['p(95)<500'],
    'http_req_duration{paso:pago}': ['p(95)<500'],
    // Metas generales de la prueba de estrés.
    http_req_duration: ['p(95)<500'],
    http_req_failed: ['rate<0.01'],
  },
};

function encabezados(extra = {}) {
  const base = { 'Content-Type': 'application/json', ...extra };
  return TOKEN ? { ...base, Authorization: `Bearer ${TOKEN}` } : base;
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
  const respuesta = http.post(`${BASE_URL}/api/v1/tarifas/reglas`, JSON.stringify(regla), {
    headers: encabezados(),
  });
  check(respuesta, { 'regla creada': (r) => r.status === 201 });
}

export default function () {
  const estimacion = http.post(
    `${BASE_URL}/api/v1/tarifas/estimaciones`,
    JSON.stringify({ tipo_vehiculo: 'auto', distancia_km: 8.2, duracion_estimada_min: 18 }),
    { headers: encabezados(), tags: { paso: 'estimacion' } },
  );
  check(estimacion, { 'estimación 200': (r) => r.status === 200 });

  // uuidv4 para que viaje_id y la Idempotency-Key nunca choquen entre VUs,
  // incluso en el nivel D (1000 VUs).
  const viaje = uuidv4();
  const tarifa = http.post(
    `${BASE_URL}/api/v1/tarifas/viajes/${viaje}/tarifa-final`,
    JSON.stringify({ tipo_vehiculo: 'auto', distancia_real_km: 8.2, duracion_real_min: 18 }),
    { headers: encabezados(), tags: { paso: 'tarifa_final' } },
  );
  check(tarifa, { 'tarifa final 201': (r) => r.status === 201 });

  const pago = http.post(
    `${BASE_URL}/api/v1/pagos`,
    JSON.stringify({
      viaje_id: viaje,
      cliente_id: uuidv4(),
      beneficiario_id: uuidv4(),
      monto: 2090,
      metodo: 'efectivo',
    }),
    { headers: encabezados({ 'Idempotency-Key': uuidv4() }), tags: { paso: 'pago' } },
  );
  check(pago, { 'pago 201': (r) => r.status === 201 });
}

// Guarda el resumen de cada nivel en rendimiento/resultados/<nivel>.json
// (montado como /scripts/resultados dentro del contenedor de k6), además de
// mostrarlo por stdout.
export function handleSummary(data) {
  return {
    stdout: textSummary(data, { indent: ' ', enableColors: true }),
    [`/scripts/resultados/${NIVEL}.json`]: JSON.stringify(data, null, 2),
  };
}
