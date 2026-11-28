# 0002. M7 cobra los viajes con los eventos de M6 por RabbitMQ

- **Estado:** aceptada
- **Fecha:** 28/11/2026
- **Grupo:** Grupo 6, módulo M7 (Tarifas, Pagos y Liquidaciones)

## Contexto

RNF-10 pide RabbitMQ para los flujos asíncronos acordados, y RNF-09 que los consumidores toleren mensajes repetidos.

El contrato oficial de M6 dice que M6 publica `TripCompleted`, "que dispara el cobro (M7)", y `TripCancelled`, del que "M7 calcula el eventual cargo de cancelación". Los dos grupos de M6 lo hacen distinto: el Grupo 5 llama a M7 por HTTP (tarifa final, pago y cargo) y el Grupo 12 solo publica los eventos.

## Decisión

M7 tiene un consumidor aparte de la API (`python -m app.eventos.consumidor`, servicio `m7-consumidor` en Docker Compose) que escucha `trip.created`, `trip.completed` y `trip.cancelled` en el exchange `m6.events`, con su propia cola `m7.trips`, como propone el contrato de M6. Con `TripCompleted` registra la tarifa final y el pago; con `TripCancelled`, el cargo si corresponde. El detalle está en el [catálogo de eventos](../catalogo-eventos.md).

Las dos formas conviven: si M6 ya registró el pago o el cargo por HTTP, el evento no lo repite, porque el pago y el cargo son únicos por viaje.

## Por qué

| Necesidad | Cómo la cubre |
| --- | --- |
| Funcionar con los dos grupos de M6 | El Grupo 5 sigue por HTTP y el Grupo 12 por eventos, sin cobrar dos veces |
| Mensajes repetidos (RNF-09) | Se guarda el `eventId` de cada evento procesado y el pago es único por viaje |
| Sin bloqueos (RNF-13) | 3 reintentos con espera creciente y, si no alcanza, cola de fallidos. El consumidor reconecta solo si RabbitMQ se cae |
| La API no depende de RabbitMQ | Si RabbitMQ no está, la API sigue atendiendo: solo se frena el consumidor |
| Un equipo con poca experiencia | `pika` con una conexión bloqueante: el consumidor es un ciclo que se lee de arriba a abajo |

## Alternativas consideradas

- **Solo HTTP, sin RabbitMQ:** M7 no cobraría los viajes del Grupo 12, y no cumpliría RNF-10.
- **El consumidor dentro de la API:** un solo contenedor menos, pero si el consumidor se traba también se traba la API.

## Consecuencias

- El cargo por cancelación necesita el `TripCreated` del viaje, porque `TripCancelled` no trae el tipo de vehículo. Si no llegó, la cancelación va a fallidos.
- Los nombres del exchange y de la cola se pueden cambiar por variables de entorno cuando el catálogo común los defina.
