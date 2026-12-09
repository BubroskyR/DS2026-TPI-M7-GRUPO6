# M7: Tarifas, Pagos y Liquidaciones (Grupo 6)

Servicio de tarifas, pagos y liquidaciones de la plataforma de movilidad del TPI 2026 de Desarrollo de Software (UTN FRRe). Cumple el contrato que compartimos con el Grupo 11, que está en el submódulo `contratos`, en `contratos/contratos/m7_tarifas/openapi.yml`. El submódulo apunta al contrato oficial de la cátedra, versión 1.1.0 (con los medios de pago del cliente).

**Estado:** responden las 26 rutas del contrato 1.1.0: tarifas, pagos, aviso de la pasarela, historial, cargos por cancelación, reembolsos, medios de pago, liquidaciones y saldos. Cada ruta valida el token del Keycloak de la cátedra y su permiso. Además, M7 cobra los viajes que M6 publica por RabbitMQ, guarda en Redis la regla de tarifa activa, escribe sus logs en JSON, tiene una [pantalla para el cliente y el conductor](m7-pantalla/README.md) y GitHub corre sus pruebas en cada cambio. También puede avisarle a M8 de cada pago cobrado y cada reembolso (apagado de fábrica, ver [Avisos a M8](#avisos-a-m8)). Falta que el realm de la cátedra tenga los permisos de M7.

## Integrantes

- Bubrosky, Rodrigo Axel Exequiel
- De Bortoli, Jorge Luis
- Dominguez, Luciano Oriel
- Gomez Arizaga, German
- Manattini, Maximo
- Moreno, Maximo
- Rivero, Tiago
- Sujoluzky, Alan
- Svriz, José Emanuel

## ⚙️ DevOps

El trabajo de DevOps sobre este módulo está documentado en la siguiente bitácora:

📒 **[Bitácora TPI DevOps](https://docs.google.com/document/d/14XJ-0KGC0pLvHALp6r6SGuVEUnhSInEj8MNiF35w47o/edit?usp=sharing)**

## Qué hace M7

Según la consigna, M7 se encarga de la estimación, el cobro, la cancelación, el reintegro y la liquidación de los viajes.

| Requerimiento | Cómo lo resuelve M7 |
| --- | --- |
| RF-7.1 Estimación de tarifa | Reglas de tarifa por tipo de vehículo, que configura un operador. Con la regla activa calcula la estimación antes del viaje y la tarifa final cuando termina |
| RF-7.2 Método de pago | El cliente registra sus medios de pago (tarjeta, billetera virtual o efectivo) y elige uno como predeterminado. M7 lo usa en sus cobros; si no tiene ninguno, el viaje se paga en efectivo |
| RF-7.3 Autorización y captura | Simuladas: en efectivo el pago se aprueba en el acto; con tarjeta o billetera virtual queda pendiente hasta que la pasarela avisa si lo aprobó o lo rechazó |
| RF-7.4 Cargo de cancelación | Si una cancelación lleva cargo, cobra el monto fijo de la regla activa con una tarjeta o billetera virtual del cliente. Si no tiene ninguna, el cargo espera hasta que registre una |
| RF-7.5 Reintegro | Reembolsos totales o parciales de un pago aprobado |
| RF-7.6 Idempotencia de pago | El pago, el cargo y el reembolso exigen `Idempotency-Key`: repetir la misma orden no cobra ni reembolsa dos veces |
| RF-7.7 Historial financiero | Cada pago guarda sus movimientos (registro, aprobación o rechazo y reembolsos), que no se modifican ni se borran |
| RF-7.8 Liquidación al conductor | Liquida a cada beneficiario por período: lo cobrado, menos la comisión de la plataforma y lo que ya cobró en efectivo |

## Con quién se integra

| Quién | Para qué |
| --- | --- |
| M1 Identidad y Acceso (Keycloak) | Emite los tokens. M7 controla el permiso de cada ruta y, si el token es de una persona, su rol |
| M5 Solicitud y Despacho | Pide la estimación antes de confirmar un viaje |
| M9 Reservas | Pide la estimación de una reserva y registra el cargo o el reembolso de una reserva cancelada |
| M6 Viajes | Cuando el viaje termina, registra la tarifa final y el pago. Si una cancelación lleva cargo, lo registra. Lo puede hacer por HTTP o con sus eventos en RabbitMQ (ver [Eventos](#eventos)) |
| M4 Ubicación | No la llama M7: la distancia y el tiempo los mandan M5, M6 y M9, que los obtienen de M4 |
| M8 Notificaciones | M7 le avisa cada pago cobrado y cada reembolso, para que M8 le avise al cliente y arme el comprobante. Le manda solo el id del cliente: el contacto lo completa M8 (ver [Avisos a M8](#avisos-a-m8)) |
| Pasarela de pago (simulada) | M7 le pide los cobros con tarjeta o billetera virtual, y ella avisa si los aprobó o los rechazó |
| Operadores | Configuran las reglas de tarifa, hacen reembolsos y generan las liquidaciones |
| Clientes | Registran sus medios de pago y consultan sus pagos, en la [pantalla del cliente](#pantalla-del-cliente) |
| Conductores | Consultan sus liquidaciones y su saldo, en la misma pantalla |

## Tecnologías

| Tecnología | Para qué |
| --- | --- |
| Python 3.12 y FastAPI | La API REST ([decisión 0001](docs/decisiones/0001-python-fastapi.md)) |
| Pydantic | Validar los cuerpos con los esquemas del contrato |
| PyJWT | Validar los tokens de Keycloak con sus claves públicas |
| SQLAlchemy y PostgreSQL 16 | La base de datos propia de M7 |
| Keycloak 23.0.6 | El M1 de la cátedra, que emite los tokens. Corre en local con su realm |
| RabbitMQ 3.13 y pika | Recibir los eventos de M6 ([decisión 0002](docs/decisiones/0002-rabbitmq-eventos-de-m6.md)) |
| Redis 7.4 | Guardar la regla de tarifa activa para las estimaciones ([decisión 0003](docs/decisiones/0003-redis-regla-activa.md)) |
| Docker y Docker Compose | Levantar todo M7 con un solo comando |
| pytest | Pruebas unitarias y de integración |
| GitHub Actions | Correr las pruebas y construir la imagen en cada cambio |
| k6 | Medir el rendimiento del recorrido crítico |
| OpenAPI 3.1 | El contrato de la API |
| React 19, keycloak-js y axios | La pantalla del cliente, como el ejemplo de la cátedra ([decisión 0004](docs/decisiones/0004-pantalla-del-cliente.md)) |
| nginx | Servir la pantalla construida |

## Arquitectura

M7 es un servicio independiente con su propia base de datos (RNF-02 y RNF-05). Por dentro está en capas: las rutas reciben cada solicitud, los servicios aplican las reglas de negocio y los modelos leen y guardan en la base. En [Estructura](#estructura) está la carpeta de cada capa.

Los diagramas de contexto, de capas y del recorrido de un viaje están en [docs/arquitectura.md](docs/arquitectura.md).

## Base de datos

PostgreSQL, propia de M7: los demás módulos no consultan sus tablas, usan la API (RNF-05). La API crea las tablas que falten al arrancar, a partir de `app/models`. No cambia las tablas que ya existen: si se cambia una tabla, en local hay que borrar la base con `docker compose down -v`.

| Tabla | Qué guarda |
| --- | --- |
| `claves_idempotencia` | Cada `Idempotency-Key` usada, con la huella del cuerpo y la respuesta que se devolvió (RF-7.6) |
| `reglas_tarifa` | Las reglas de tarifa de cada tipo de vehículo. Un índice único deja una sola activa por tipo |
| `tarifas_finales` | La tarifa final de cada viaje terminado, con su desglose. El viaje es la clave primaria: hay una sola por viaje |
| `medios_pago` | Las tarjetas, billeteras virtuales y el efectivo de cada cliente. De una tarjeta guarda solo el token de la pasarela y los últimos 4 dígitos (RNF-19). Un índice único deja un solo predeterminado por cliente. Un medio dado de baja no se borra |
| `pagos` | Los pagos de los viajes y los cargos por cancelación, con su estado. Índices únicos dejan un solo pago y un solo cargo no rechazados por viaje (RNF-08) |
| `movimientos_pago` | El historial de cada pago: registro, aprobación, rechazo y reembolsos, con quién lo hizo (RF-7.7). No se modifica ni se borra |
| `reembolsos` | Los reembolsos totales o parciales de cada pago (RF-7.5) |
| `liquidaciones` | Las liquidaciones de cada beneficiario por período, con sus pagos e importes (RF-7.8). Cada pago anota en qué liquidación está |
| `eventos_procesados` | El `eventId` de cada evento de M6 que M7 ya procesó, con lo que hizo: un evento repetido no se procesa dos veces (RNF-09) |
| `viajes_de_m6` | El tipo de vehículo, el cliente y la reserva de cada viaje que creó M6, para calcular el cargo si se cancela |

## API

Las rutas del contrato. El detalle de cada una (cuerpos, respuestas y errores) está en el contrato, y con la API levantada, http://localhost:8000/docs permite probarlas (el botón **Authorize** recibe el token).

| Método | Ruta | Qué hace |
| --- | --- | --- |
| GET | `/health` | Disponibilidad del servicio y de su base |
| POST | `/api/v1/tarifas/estimaciones` | Estimar la tarifa de un viaje |
| POST | `/api/v1/tarifas/viajes/{viaje_id}/tarifa-final` | Calcular y registrar la tarifa final de un viaje terminado |
| GET | `/api/v1/tarifas/viajes/{viaje_id}/tarifa-final` | Consultar la tarifa final de un viaje |
| GET | `/api/v1/tarifas/reglas` | Listar las reglas de tarifa |
| POST | `/api/v1/tarifas/reglas` | Crear una regla de tarifa |
| GET | `/api/v1/tarifas/reglas/{regla_id}` | Consultar una regla de tarifa |
| PATCH | `/api/v1/tarifas/reglas/{regla_id}` | Modificar una regla de tarifa |
| POST | `/api/v1/pagos` | Registrar el pago de un viaje |
| GET | `/api/v1/pagos` | Listar pagos |
| GET | `/api/v1/pagos/{pago_id}` | Consultar un pago |
| GET | `/api/v1/pagos/{pago_id}/movimientos` | Historial de un pago |
| POST | `/api/v1/pagos/{pago_id}/reembolsos` | Reembolsar todo o parte de un pago |
| GET | `/api/v1/pagos/{pago_id}/reembolsos` | Listar los reembolsos de un pago |
| POST | `/api/v1/pagos/webhooks/pasarela` | Recibir el resultado que informa la pasarela |
| POST | `/api/v1/cargos-cancelacion` | Registrar el cargo fijo por una cancelación |
| POST | `/api/v1/medios-pago` | Registrar un medio de pago del cliente |
| GET | `/api/v1/medios-pago` | Listar los medios de pago |
| PATCH | `/api/v1/medios-pago/{medio_pago_id}` | Elegir el medio predeterminado o cambiar su alias |
| DELETE | `/api/v1/medios-pago/{medio_pago_id}` | Dar de baja un medio de pago |
| POST | `/api/v1/liquidaciones` | Generar la liquidación de un beneficiario |
| GET | `/api/v1/liquidaciones` | Listar liquidaciones |
| GET | `/api/v1/liquidaciones/saldos/{beneficiario_id}` | Consultar el saldo de un beneficiario |
| GET | `/api/v1/liquidaciones/{liquidacion_id}` | Consultar una liquidación |
| POST | `/api/v1/liquidaciones/{liquidacion_id}/transferencia` | Registrar la transferencia al beneficiario |
| POST | `/api/v1/liquidaciones/{liquidacion_id}/anulacion` | Anular una liquidación pendiente |

## Tokens y permisos

Cada ruta, menos `GET /health` y el aviso de la pasarela, pide un token de Keycloak (M1) en `Authorization: Bearer <token>` con el permiso que dice el contrato (`tarifas:read`, `pagos:write`, etc.). M7 controla la firma del token con las claves públicas de Keycloak, que no esté vencido y que sea del realm `ds-2026-realm`. Sin token, o con uno inválido, responde `401`; sin el permiso, `403`; si Keycloak no responde, `503`.

Si el token es de una persona, M7 también mira su rol (RF-1.3), en `realm_access.roles` o en `roles`, donde los pone el realm de la cátedra:

- un `CLIENTE` solo ve sus pagos y maneja sus medios de pago; no puede registrar pagos, cargos ni reembolsos;
- un `CONDUCTOR` solo ve sus liquidaciones y su saldo;
- un `OPERADOR` ve todo.

El `sub` del token de la persona es su `cliente_id` o su `beneficiario_id`. Los módulos usan su cuenta de servicio, sin esos roles.

Docker Compose levanta el Keycloak de la cátedra con su realm, que lee del submódulo (`contratos/keycloak/realm-config`). Cada grupo pide su token con su cliente; el `client_secret` está en ese archivo:

```bash
curl -X POST http://localhost:8080/realms/ds-2026-realm/protocol/openid-connect/token \
  -d grant_type=client_credentials -d client_id=grupo-06 -d client_secret=<client_secret de grupo-06>
```

El realm de la cátedra todavía no tiene los permisos de M7: con ese token, M7 responde `403`. Mientras tanto, para desarrollar o integrarse con otro módulo, se puede poner `AUTH_DISABLED=true` en el `.env`: M7 deja de pedir el token.

## Pasarela de pago simulada

Con tarjeta o billetera virtual, M7 le pide el cobro a una pasarela simulada (`app/services/pasarela.py`, RF-7.3): el pago queda `pendiente`, con su `referencia_externa`. Para simular el aviso de la pasarela, se llama a la ruta del aviso con el secreto del `.env`:

```bash
curl -X POST http://localhost:8000/api/v1/pagos/webhooks/pasarela \
  -H "Content-Type: application/json" \
  -H "X-Webhook-Secret: <PASARELA_WEBHOOK_SECRET>" \
  -d '{"pago_id": "<id del pago>", "referencia_externa": "<referencia_externa del pago>", "estado": "aprobado"}'
```

Con `"estado": "rechazado"`, el pago queda rechazado y el viaje se puede volver a cobrar.

## Eventos

M7 escucha por RabbitMQ los eventos que publica M6 (RNF-10), con el formato del contrato oficial de M6: exchange `m6.events`, cola `m7.trips`.

| Evento de M6 | Qué hace M7 |
| --- | --- |
| `TripCreated` | Guarda el tipo de vehículo y la reserva del viaje |
| `TripCompleted` | Calcula la tarifa final y registra el pago, con el medio predeterminado del cliente o en efectivo |
| `TripCancelled` | Registra el cargo si el cliente canceló con el conductor en el lugar, o si el conductor canceló porque el cliente no se presentó |

Cada evento se procesa una sola vez, aunque llegue repetido (RNF-09). Si M6 ya registró el pago por HTTP, el evento no lo repite. Lo que no se puede procesar va a la cola `m7.trips.fallidos`. El detalle está en el [catálogo de eventos](docs/catalogo-eventos.md).

Lo escucha `m7-consumidor`, un servicio aparte con el mismo código que la API. La consola de RabbitMQ está en http://localhost:15672 (usuario y clave del `.env`): ahí se puede publicar un evento a mano en `m6.events` para probar.

## Avisos a M8

Cuando un pago queda cobrado (en efectivo al registrarlo; con tarjeta o billetera, cuando la pasarela lo aprueba) y cuando se registra un reembolso, M7 le avisa a M8 por HTTP, como pide el contrato de M8: `POST /api/v1/eventos` con `PAGO_CAPTURADO` o `REINTEGRO_REGISTRADO`. M8 le avisa al cliente y arma el comprobante (RF-8.4).

```json
{
  "eventoId": "…",
  "tipo": "PAGO_CAPTURADO",
  "origen": "M7",
  "ocurridoEn": "2026-12-02T12:00:00Z",
  "viajeId": "…",
  "pagoId": "…",
  "destinatarios": [{ "usuarioId": "<id del cliente>", "rol": "CLIENTE" }],
  "detalle": { "importe": { "monto": 2090.0, "moneda": "ARS" } }
}
```

- **Sin el contacto del cliente.** M7 no tiene su email ni su teléfono (son de M2). Los dos M8 (Grupos 7 y 10) aceptan el aviso solo con el id y el rol: el contacto lo completan ellos.
- **Apagado de fábrica** (`AVISAR_A_M8=false`). Para prenderlo, completar en el `.env` `AVISAR_A_M8=true`, `M8_URL` y el cliente de Keycloak de M7 (`M8_CLIENT_ID`, `M8_CLIENT_SECRET`), y volver a levantar M7 (`docker compose up -d`).
- **Nunca frena un pago.** El aviso sale en segundo plano, después de guardar el pago. Si M8 no contesta en 3 segundos (`M8_TIMEOUT_SEGUNDOS`) o responde un error, el pago queda igual y el problema se anota en el log.
- **Una sola vez.** El mismo pago o reembolso manda siempre el mismo `eventoId`, la clave de idempotencia de M8. Un pago que se repite con la misma `Idempotency-Key`, o un aviso repetido de la pasarela, no vuelve a avisar.
- **Token de módulo.** M7 pide su token a Keycloak con `client_credentials` y lo reutiliza hasta poco antes de que venza. M8 pide el rol `SERVICIO`, que los dos M8 le dan al rol `tarifas-be` de los clientes de M7 en el realm de la cátedra.
- Un pago sin viaje (el cargo de una reserva cancelada) no se avisa: M8 exige `viajeId`.

El código está en `m7-tarifas/app/services/avisos_m8.py`.

Para probarlo con el M8 del Grupo 7 en la misma computadora, un solo comando levanta los dos, hace un pago y un reembolso y muestra los comprobantes que armó M8: `./integracion/con-m8-grupo7.sh` ([cómo funciona y cómo hacerlo en Windows](docs/integracion-m8-grupo7.md)).

## Reglas de tarifa iniciales

M7 arranca sin reglas de tarifa: las crea un operador con `POST /api/v1/tarifas/reglas` (permiso `tarifas:write`). Mientras no haya una regla activa para el tipo de vehículo, la estimación y la tarifa final responden 422 (`/errores/sin-regla-activa`).

Para probar la integración sin crear la regla a mano, poner `CARGAR_REGLAS_INICIALES=true` en el `.env` y volver a levantar M7 (`docker compose up -d`). Al arrancar crea una regla activa para cada tipo de vehículo que no tenga una. Si ya hay una, no la toca:

| Tipo | Tarifa base | Por km | Por minuto | Mínima | Cargo por cancelación |
| --- | --- | --- | --- | --- | --- |
| `auto` | 500 | 150 | 20 | 1000 | 800 |
| `moto` | 300 | 90 | 12 | 600 | 500 |

Los valores están en `m7-tarifas/app/services/reglas_iniciales.py`.

## Caché de la regla activa

La estimación busca la regla de tarifa activa primero en Redis (RNF-11). La guarda 60 segundos y la borra apenas un operador crea o cambia una regla. La tarifa final y los cargos siempre leen la base. Si Redis no responde, M7 usa la base (RNF-13). El detalle está en la [decisión 0003](docs/decisiones/0003-redis-regla-activa.md).

## Pantalla del cliente

En http://localhost:3000, el cliente agrega sus medios de pago y ve sus pagos, y el conductor ve su saldo y sus liquidaciones (RNF-15). Muestra los estados de espera, confirmación, rechazo, cancelación, error y recuperación. Para entrar: `cliente-prueba` o `conductor-prueba`, con la clave `CLAVE_USUARIOS_PRUEBA` del `.env`. Cómo está hecha, cómo cambiarla y un recorrido para la demo: [m7-pantalla/README.md](m7-pantalla/README.md).

Para que el navegador pueda llamarla, la API acepta las páginas de `CORS_ORIGENES`. Las listas de pagos y de liquidaciones van de la más nueva a la más vieja.

## Logs

Cada línea del log es un objeto JSON (RNF-14) con la fecha, el nivel, el mensaje y el `request_id` de la solicitud (el `X-Request-Id`). Si se conocen, también lleva el `viaje_id`, la `reserva_id`, el `pago_id` o la `liquidacion_id`. Cada solicitud deja una línea con su método, su ruta, su estado y cuánto tardó:

```json
{"fecha": "2026-11-28T19:04:56.387+00:00", "nivel": "INFO", "logger": "m7", "mensaje": "Solicitud atendida", "request_id": "pedido-123", "pago_id": "5cb3f3bf-9694-4989-94a6-ff2e91b39450", "metodo": "GET", "ruta": "/api/v1/pagos/5cb3f3bf-9694-4989-94a6-ff2e91b39450", "estado": 200, "duracion_ms": 4.1}
```

Nunca se escriben tokens, claves, encabezados, parámetros de la URL ni cuerpos (RNF-19).

## Cómo levantarlo con Docker

Hace falta Docker Desktop.

1. Clonar el repo con el submódulo de contratos:

   ```bash
   git clone --recurse-submodules https://github.com/FRRe-DS/2026-06-TPI.git
   cd 2026-06-TPI
   ```

2. Crear el `.env` y completar las claves vacías:

   ```bash
   cp .env.example .env
   ```

3. Levantar M7: la API, el consumidor de eventos, la base de datos, Redis, RabbitMQ, Keycloak y la pantalla del cliente:

   ```bash
   docker compose up --build -d
   docker compose ps
   ```

4. Probar:
   - http://localhost:8000/health responde `{"status": "ok"}`;
   - http://localhost:8000/docs muestra la API para probarla;
   - http://localhost:3000 es la [pantalla del cliente](#pantalla-del-cliente) (usuario `cliente-prueba` o `conductor-prueba` y la clave `CLAVE_USUARIOS_PRUEBA` del `.env`);
   - http://localhost:8080 es la consola de Keycloak (usuario `admin` y la clave del `.env`);
   - http://localhost:15672 es la consola de RabbitMQ (usuario y clave del `.env`).

Para ver qué hace la API: `docker compose logs -f m7-api`; y el consumidor de eventos: `docker compose logs -f m7-consumidor`. Para apagar todo: `docker compose down` (con `-v` también se borran los datos de la base).

## Cómo correrlo sin Docker

Hace falta Python 3.12. La base de datos sí corre en Docker:

```bash
docker compose up -d m7-db
cd m7-tarifas
python -m venv .venv
source .venv/bin/activate        # en Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

En el `.env`, la clave de `DATABASE_URL` tiene que ser la misma que `POSTGRES_PASSWORD`.

## Pruebas

```bash
cd m7-tarifas
pytest
```

Así nomás, las pruebas usan un archivo SQLite temporal y corren sin Docker. Para correrlas contra PostgreSQL, la misma base que usa M7 (pruebas de integración, RNF-07), se crea una base solo para las pruebas y se la indica en `PRUEBAS_DATABASE_URL`:

```bash
docker compose up -d m7-db
docker compose exec m7-db createdb -U m7 m7_pruebas
export PRUEBAS_DATABASE_URL=postgresql+psycopg://m7:<clave>@localhost:5432/m7_pruebas
# en Windows (PowerShell): $env:PRUEBAS_DATABASE_URL = "postgresql+psycopg://m7:<clave>@localhost:5432/m7_pruebas"
pytest
```

`<clave>` es la de `POSTGRES_PASSWORD`. Cada prueba borra los datos de esa base: nunca hay que apuntarla a la base `m7`, la de desarrollo.

`tests/test_contrato.py` controla que cada operación de la API esté en el contrato oficial. Se saltea mientras el submódulo no tenga el contrato con sus rutas.

Las pruebas de la caché y de los eventos usan un Redis y un RabbitMQ de verdad si están `PRUEBAS_REDIS_URL` y `PRUEBAS_RABBITMQ_URL`. Si no, usan un Redis en memoria y le pasan los eventos directo al consumidor.

Casi todas las pruebas corren sin token (`AUTH_DISABLED=true`) para probar las reglas de negocio. `tests/test_seguridad.py` vuelve a pedir el token: levanta un "Keycloak de prueba" que publica una clave pública, firma los tokens con su clave privada y controla que cada ruta pida el permiso del contrato.

## Integración continua

En cada PR y en cada cambio en `main`, GitHub Actions ([.github/workflows/m7.yml](.github/workflows/m7.yml), RNF-17):

1. corre las pruebas con SQLite;
2. las vuelve a correr con PostgreSQL, Redis y RabbitMQ de verdad (RNF-07);
3. corre el análisis estático de seguridad con Bandit;
4. corre las pruebas E2E del recorrido crítico contra la API real en contenedores;
5. construye la imagen de la API;
6. en `main`, la publica en GitHub Container Registry, con la versión y el commit (RNF-04);
7. corre las pruebas de la pantalla del cliente, la construye y construye su imagen.

Aparte, [CodeQL](.github/workflows/codeql.yml) analiza el código y los workflows en cada PR, en cada cambio en `main` y una vez por semana. El resultado de todo se ve en la pestaña **Actions** del repo y en cada PR. Más detalle en la sección [DevOps](#devops).

## Rendimiento

La meta del recorrido crítico de M7 (RNF-16), cómo medirla con k6 y el último resultado están en [rendimiento/README.md](rendimiento/README.md). El 28/11/2026, con 20 solicitudes a la vez, el 95% de las estimaciones respondió en 104 ms y el 95% de los pagos en 286 ms, sin errores.

## Dependencias

`m7-tarifas/requirements.txt` tiene la versión exacta de cada dependencia, para que la instalación sea igual en todas las máquinas (filmina DS-02). Para sumar una librería: `pip install <librería>`, después `pip freeze > requirements.txt`, y se suben los dos cambios juntos.

## Variables de entorno

| Variable | Para qué |
| --- | --- |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | Base de datos de M7 |
| `KEYCLOAK_ADMIN_PASSWORD` | Clave del usuario `admin` de Keycloak en local |
| `CLAVE_USUARIOS_PRUEBA` | Clave de `cliente-prueba` y `conductor-prueba`, para entrar a la pantalla en local |
| `CORS_ORIGENES` | Las páginas que pueden llamar a la API desde el navegador, separadas por comas. `docker-compose.yml` pone la pantalla, http://localhost:3000 |
| `AUTH_DISABLED` | `true` saltea la validación del token; solo para desarrollar o integrarse mientras el realm no tenga los permisos de M7 |
| `PASARELA_WEBHOOK_SECRET` | Clave que manda la pasarela simulada en `X-Webhook-Secret` |
| `COMISION_PLATAFORMA` | Comisión de las liquidaciones (`0.20` es 20%) |
| `CARGAR_REGLAS_INICIALES` | `true` crea al arrancar una regla de tarifa activa para auto y otra para moto, si no hay una. Para los grupos que prueban su integración. De fábrica `false`: M7 arranca sin reglas ([más abajo](#reglas-de-tarifa-iniciales)) |
| `AVISAR_A_M8` | `true` le avisa a M8 cada pago cobrado y cada reembolso. De fábrica `false` ([Avisos a M8](#avisos-a-m8)) |
| `M8_URL` | Dónde está M8, sin la ruta. Por ejemplo, `http://localhost:8088` |
| `M8_CLIENT_ID`, `M8_CLIENT_SECRET` | El cliente de Keycloak con el que M7 pide su token para M8 (por ejemplo `grupo-06`). Sin cliente, el aviso sale sin token |
| `KEYCLOAK_TOKEN_URI` | Dónde se pide ese token. Vacía, el mismo Keycloak de `KEYCLOAK_JWKS_URI` |
| `M8_TIMEOUT_SEGUNDOS` | Cuánto espera M7 a M8 y a Keycloak antes de darse por vencido (3 de fábrica) |
| `KEYCLOAK_ISSUER_URI`, `KEYCLOAK_JWKS_URI` | Quién emite los tokens y de dónde se bajan sus claves públicas. Ya vienen en `docker-compose.yml` |
| `RABBITMQ_USER`, `RABBITMQ_PASSWORD` | Usuario y clave de RabbitMQ |
| `REDIS_URL`, `RABBITMQ_URL` | Conexión a Redis y a RabbitMQ. Ya vienen en `docker-compose.yml`. Sin `REDIS_URL`, M7 funciona sin caché |
| `CACHE_REGLA_SEGUNDOS` | Cuánto dura guardada la regla activa en Redis (60 de fábrica) |
| `EVENTOS_M6_EXCHANGE`, `EVENTOS_M6_COLA` | El exchange de M6 y la cola de M7 (`m6.events` y `m7.trips` de fábrica) |
| `DATABASE_URL` | Conexión a la base, solo para correr sin Docker |

## Estructura

```text
contratos/            submódulo con los contratos de la cátedra
m7-tarifas/           el servicio
  app/main.py         arranca FastAPI y suma las rutas
  app/core/           lo común a todas las rutas: configuración, base de datos, errores,
                      X-Request-Id, logs, caché, control de cuerpos, paginación e Idempotency-Key
  app/routers/        las rutas, agrupadas como en el contrato
  app/schemas/        los cuerpos del contrato
  app/models/         las tablas de la base
  app/services/       las reglas de negocio
  app/eventos/        el consumidor de los eventos de M6
  tests/              pruebas
m7-pantalla/          la pantalla del cliente (React), su imagen, lo que se agrega
                      al Keycloak local y el script de la demo
rendimiento/          la prueba de carga con k6 y sus resultados
integracion/          el script que levanta M7 junto con el M8 del Grupo 7 y prueba los avisos
.github/workflows/    la integración continua
docs/arquitectura.md  diagramas de contexto, de capas y del recorrido de un viaje
docs/catalogo-eventos.md  los eventos que M7 recibe y manda
docs/integracion-m8-grupo7.md  cómo probar M7 junto con el M8 del Grupo 7
docs/decisiones/      registro de decisiones
```

## DevOps

En cada PR y en cada cambio en `main`, GitHub Actions corre, en orden: las pruebas unitarias con SQLite, las pruebas de integración con PostgreSQL/Redis/RabbitMQ, el análisis estático de seguridad con [Bandit](https://bandit.readthedocs.io/) (`bandit -r app -ll`), las pruebas E2E del recorrido crítico contra la API real en contenedores ([m7-tarifas/tests_e2e/](m7-tarifas/tests_e2e/)) y, si todo pasó, la construcción y publicación de la imagen en GitHub Container Registry ([.github/workflows/m7.yml](.github/workflows/m7.yml)). En paralelo, corre las pruebas de la [pantalla del cliente](#pantalla-del-cliente) y construye su imagen. Además, [CodeQL](.github/workflows/codeql.yml) analiza el código Python y los propios workflows en cada PR, en cada cambio en `main` y una vez por semana.

### Observabilidad (OpenTelemetry → Grafana Cloud)

La API y el consumidor de eventos corren con `opentelemetry-instrument`, que manda métricas, trazas y logs por OTLP. Sin configurar nada, `OTEL_SDK_DISABLED` queda en `true` (de fábrica): no se exporta nada y no hay errores en los logs. Para activarlo:

1. En el `.env`, poner `OTEL_SDK_DISABLED=false` y completar `OTEL_EXPORTER_OTLP_ENDPOINT`, `OTEL_EXPORTER_OTLP_PROTOCOL` y `OTEL_EXPORTER_OTLP_HEADERS` con los datos de Grafana Cloud > Connections > OpenTelemetry (OTLP) (ver los comentarios de ejemplo en [.env.example](.env.example)).
2. `docker compose up --build -d m7-api m7-consumidor` para que tomen las variables nuevas.

### Prueba de estrés con k6

[rendimiento/recorrido-critico.js](rendimiento/recorrido-critico.js) corre en 4 niveles de carga, con una rampa de 30 s, 1 min estable y 15 s de bajada:

```bash
docker compose --profile carga run --rm -e VUS=50   -e NIVEL=A k6   # A: base
docker compose --profile carga run --rm -e VUS=100  -e NIVEL=B k6   # B: intermedio
docker compose --profile carga run --rm -e VUS=500  -e NIVEL=C k6   # C: alto
docker compose --profile carga run --rm -e VUS=1000 -e NIVEL=D k6   # D: extremo
```

Cada corrida guarda su resumen en `rendimiento/resultados/<nivel>.json` (no se versiona). Si el `.env` tiene las variables de Grafana Cloud completas, k6 también manda sus métricas por OpenTelemetry (`K6_OTEL_*`); sin ellas, corre igual pero sin ese export. k6 no corre en el CI: es manual, contra un entorno levantado a mano.

## Decisiones

- [0001. Python y FastAPI](docs/decisiones/0001-python-fastapi.md)
- [0002. M7 cobra los viajes con los eventos de M6 por RabbitMQ](docs/decisiones/0002-rabbitmq-eventos-de-m6.md)
- [0003. Redis guarda la regla de tarifa activa para las estimaciones](docs/decisiones/0003-redis-regla-activa.md)
- [0004. La pantalla del cliente se hace con React y keycloak-js, como el ejemplo de la cátedra](docs/decisiones/0004-pantalla-del-cliente.md)
