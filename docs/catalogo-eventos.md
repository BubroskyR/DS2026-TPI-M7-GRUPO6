# Catálogo de eventos de M7 (RNF-03, RNF-10)

Los eventos que M7 recibe y manda por RabbitMQ. Es la parte de M7 del catálogo común de eventos: si el catálogo común cambia un nombre, se cambia la variable de entorno, sin tocar el código (RNF-06).

## Eventos que M7 recibe

### De M6 (Viajes)

El formato de los eventos es el del contrato oficial de M6 (`contratos/contratos/m6_viajes/openapi.yml`, esquemas `EventEnvelope`, `TripCreatedEvent`, `TripCompletedEvent` y `TripCancelledEvent`). El transporte es el que propone ese contrato mientras el catálogo común no diga otra cosa.

| Dato | Valor | Variable de entorno |
| --- | --- | --- |
| Exchange | `m6.events`, tipo `topic`, duradero | `EVENTOS_M6_EXCHANGE` |
| Cola de M7 | `m7.trips`, duradera | `EVENTOS_M6_COLA` |
| Routing keys | `trip.created`, `trip.completed` y `trip.cancelled` | |
| Cola de fallidos | `m7.trips.fallidos` | Se arma con el nombre de la cola |

| Evento | Qué usa M7 | Qué hace M7 |
| --- | --- | --- |
| `TripCreated` | `tripId`, `clientId`, `vehicleType`, `reservationId` | Guarda el tipo de vehículo y la reserva del viaje: `TripCancelled` no los trae y el cargo depende de la regla del tipo de vehículo |
| `TripCompleted` | `tripId`, `clientId`, `driverId`, `vehicleType`, `closure.distanceKm`, `closure.durationSeconds` | Calcula la tarifa final con la distancia y la duración exacta, y registra el pago por ese total. El pago no lleva método: M7 usa el medio predeterminado del cliente y, si no tiene, efectivo (contrato 1.1.0). El conductor (`driverId`) es el beneficiario |
| `TripCancelled` | `tripId`, `clientId`, `cancelledBy`, `reason`, `previousState` | Registra el cargo por cancelación si el cliente canceló con el conductor ya en el lugar (`CLIENT` desde `DRIVER_ARRIVED`) o si el conductor canceló porque el cliente no se presentó (`DRIVER` con `CLIENT_NO_SHOW`). Es la regla que acordamos con M6 (Grupo 5). En los demás casos no hay cargo |

`CAR` y `AUTO` son `auto`, y `MOTORCYCLE` y `MOTO` son `moto`. El contrato oficial de M6 dice `CAR` y `MOTORCYCLE` (así los manda el Grupo 5), y el Grupo 12 manda `AUTO` y `MOTO`, como los demás módulos: M7 acepta los cuatro, en mayúsculas o minúsculas. Los demás eventos de M6 no le sirven a M7, y su cola no los recibe.

#### Cómo se procesan

- **Una sola vez (RNF-09).** M7 guarda el `eventId` de cada evento procesado (tabla `eventos_procesados`): si llega repetido, no hace nada. Además, el pago y el cargo son únicos por viaje: si M6 ya los registró por HTTP, el evento no los repite.
- **Confirmación al final.** El mensaje se confirma (ack) recién cuando M7 terminó. Si el consumidor se cae antes, RabbitMQ lo entrega de nuevo.
- **Reintentos limitados (RNF-13).** Si la base o la pasarela no responden, M7 reintenta 3 veces, esperando 1, 2 y 4 segundos. Si sigue sin poder, el mensaje va a `m7.trips.fallidos`.
- **Lo que no sirve va a fallidos.** Un mensaje que no es JSON, que no es un evento de M6, que trae una versión distinta de la 1, un viaje de 0 km o 0 segundos (el contrato de M7 pide más de 0), un viaje sin regla activa, o una cancelación con cargo sin el `TripCreated` del viaje. Queda en `m7.trips.fallidos` para revisarlo a mano, con su motivo en el log.
- **Correlación (RNF-14).** Los logs de cada evento llevan su `correlationId` como `request_id`, más el `viaje_id`, el `pago_id`, el `evento_id` y el tipo de evento.

## Eventos que M7 manda

Dos, a M8, por HTTP (`POST /api/v1/eventos`), como pide el contrato de M8. Están apagados de fábrica (`AVISAR_A_M8=false`).

| Evento | Cuándo lo manda M7 | Importe |
| --- | --- | --- |
| `PAGO_CAPTURADO` | Un pago queda aprobado: en efectivo al registrarlo (por HTTP o por el `TripCompleted` de M6), con tarjeta o billetera cuando la pasarela lo aprueba | El monto del pago |
| `REINTEGRO_REGISTRADO` | Se registra un reembolso de un pago | El monto reembolsado |

- Los dos llevan `pagoId` y `viajeId` (M8 los exige). Un pago sin viaje no se avisa.
- Como destinatario va solo `{ "usuarioId": <id del cliente>, "rol": "CLIENTE" }`: M7 no tiene el contacto del cliente, y los dos M8 (Grupos 7 y 10) lo completan ellos.
- El `eventoId` sale siempre igual para el mismo pago o reembolso, así M8 no avisa dos veces.
- Si M8 no responde, el pago no se frena ni se rompe: queda anotado en el log.

El detalle está en el README, sección [Avisos a M8](../README.md#avisos-a-m8).
