# Rendimiento de M7 (RNF-16)

RNF-16 pide definir y medir al menos una meta del recorrido crítico. El de M7 son las dos cosas que están en el camino de cada viaje:

- la **estimación**, que piden M5 y M9 antes de confirmar el viaje;
- el **cobro del viaje terminado**: la tarifa final y el pago.

## Metas

Con 20 solicitudes a la vez durante 1 minuto:

| Paso | Meta |
| --- | --- |
| Estimación | El 95% responde en menos de 300 ms |
| Tarifa final | El 95% responde en menos de 500 ms |
| Pago | El 95% responde en menos de 500 ms |
| Errores | Menos del 1% de las solicitudes |

Las metas están en `thresholds` de [recorrido-critico.js](recorrido-critico.js): si alguna no se cumple, k6 termina con error.

## Cómo medir

Con M7 levantado (`docker compose up --build -d`), se corre con el servicio `k6` del `docker-compose.yml` (perfil `carga`), en alguno de los 4 niveles (A=50, B=100, C=500, D=1000 VUs):

```bash
docker compose --profile carga run --rm -e VUS=50 -e NIVEL=A k6
```

El resultado completo (métricas, percentiles) queda en `rendimiento/resultados/A.json`. Sin token (`AUTH_DISABLED=true` en el `.env`, el caso de fábrica) no hace falta nada más; con autenticación activa, se agrega `-e TOKEN=<token>` con los permisos `tarifas:write` y `pagos:write`. Más detalle de los 4 niveles y cómo activar las métricas de k6 en Grafana Cloud: sección "DevOps" del [README](../README.md).

## Resultado del 28/11/2026

Todo con Docker Compose en una misma máquina de 4 núcleos: la API (un solo proceso de uvicorn), PostgreSQL, Redis, RabbitMQ, Keycloak de la cátedra (con tokens de verdad) y k6.

| Paso | Mediana | 95% | 99% | Máximo |
| --- | --- | --- | --- | --- |
| Estimación | 68 ms | 104 ms | 140 ms | 214 ms |
| Tarifa final | 121 ms | 180 ms | 216 ms | 284 ms |
| Pago | 196 ms | 286 ms | 320 ms | 389 ms |

- 9067 solicitudes en 1 minuto: 150 por segundo, sin ningún error.
- 3022 viajes cobrados completos (estimación, tarifa final y pago).
- Se cumplieron las cuatro metas.
