# Pantalla del cliente de M7 (RNF-15)

Una pantalla web, que se adapta al celular y a la computadora, donde:

- el **cliente** agrega sus medios de pago, elige con cuál se cobran sus viajes y ve sus pagos, con su historial y sus reembolsos;
- el **conductor** ve su saldo y sus liquidaciones.

La RNF-15 pide un "cliente responsivo con estados claros de espera, confirmación, rechazo, cancelación, error y recuperación". Está hecha como el ejemplo de la cátedra ([2025-TPI-ejemplo, `stock-frontend/stock-ui`](https://github.com/FRRe-DS/2025-TPI-ejemplo/tree/main/stock-frontend/stock-ui)): React, `keycloak-js` para iniciar sesión, `axios` para llamar a M7 con el token y `react-router-dom` para las páginas. Solo usa rutas que M7 ya tiene en el contrato. Por qué así está en la [decisión 0004](../docs/decisiones/0004-pantalla-del-cliente.md).

## Los seis estados

| Estado de la RNF-15 | Qué ve la persona | Dónde está |
| --- | --- | --- |
| Espera | Una rueda mientras M7 contesta. "Guardando…" con el botón bloqueado, para no mandar dos veces. Un pago con tarjeta queda "Procesando el pago" hasta que la pasarela contesta, y la lista se actualiza sola cada 5 segundos | `hooks/useCarga.js`, `hooks/useEnvio.js`, `hooks/useActualizacionPeriodica.js` |
| Confirmación | "Guardamos tu tarjeta", "Se aprobó tu pago de $ 2.090,00", "Pago aprobado", "Transferida" | `components/Aviso.js`, `components/EstadoPago.js` |
| Rechazo | "Se rechazó tu pago": no se cobró nada, y un enlace para elegir otro medio. Si M7 no acepta un pedido (409 o 422), su motivo | `components/EstadoPago.js`, `services/errores.js` |
| Cancelación | Antes de dar de baja un medio de pago se pide confirmar, y se puede cancelar. Los cargos por cancelación, los reembolsos y las liquidaciones anuladas tienen su propio color | `components/Confirmar.js`, `pages/MediosDePago.js` |
| Error | Qué pasó y qué hacer: M7 no responde, tardó demasiado, la sesión venció, no hay permiso. Con el código de la solicitud (`X-Request-Id`) para buscarlo en los logs | `services/errores.js`, `components/AvisoDeError.js` |
| Recuperación | Si M7 no responde, la pantalla lo vuelve a intentar sola (3 veces, con cuenta regresiva) y cuando vuelve internet. "Reintentar ahora" a mano. El formulario no pierde lo escrito. Si la sesión venció, "Volver a iniciar sesión" | `hooks/useCarga.js`, `pages/MediosDePago.js` |

Cada estado tiene su color, su ícono y su texto, así no depende solo del color, y los lectores de pantalla lo leen apenas aparece.

## Cómo levantarla

Con Docker, junto con todo M7, desde la raíz del repo:

1. En el `.env`, completar `CLAVE_USUARIOS_PRUEBA` (la clave de los usuarios de prueba).
2. `docker compose up --build -d`
3. Abrir http://localhost:3000 y entrar con:
   - `cliente-prueba` (rol `CLIENTE`): medios de pago y pagos;
   - `conductor-prueba` (rol `CONDUCTOR`): liquidaciones.

   La clave de los dos es la de `CLAVE_USUARIOS_PRUEBA`.

### Por qué hay un Keycloak "agregado"

El realm de la cátedra todavía no tiene lo que la pantalla necesita: los permisos de M7, los roles de las personas, usuarios con esos roles y un cliente para el navegador (los clientes `grupo-XX` tienen clave, y un navegador no puede guardar una clave). Se lo pedimos a la cátedra. Mientras tanto, el servicio `keycloak-pantalla` de `docker-compose.yml` corre [`keycloak/configurar.sh`](keycloak/configurar.sh), que lo agrega al Keycloak local cada vez que se levanta, sin tocar el archivo del realm de la cátedra.

## Demo: simular lo que hacen los otros módulos

Para ver los estados, alguien tiene que cobrar viajes, y eso lo hacen M6, la pasarela y los operadores. [`demo/simular.py`](demo/simular.py) lo hace con las rutas de M7. Solo usa Python, sin instalar nada, y lee las claves del `.env`. Con la pantalla abierta como `cliente-prueba`:

```bash
python3 m7-pantalla/demo/simular.py pago              # un viaje de $ 2.090: 10 s "Procesando" y se aprueba
python3 m7-pantalla/demo/simular.py pago --rechazar   # ... y se rechaza
python3 m7-pantalla/demo/simular.py cargo             # un cargo por cancelación
python3 m7-pantalla/demo/simular.py pasarela          # la pasarela aprueba los cobros que quedaron pendientes
python3 m7-pantalla/demo/simular.py reembolso         # devuelve la mitad del último pago aprobado
python3 m7-pantalla/demo/simular.py liquidacion       # liquida los viajes de conductor-prueba
python3 m7-pantalla/demo/simular.py transferencia     # transfiere esa liquidación
```

En Windows, `python` en lugar de `python3`. Un recorrido para la presentación:

1. Entrar como `cliente-prueba`. En **Mis medios de pago** no hay ninguno: los viajes se pagan en efectivo.
2. Agregar una tarjeta (últimos 4 números, por ejemplo 4242): **confirmación**.
3. Correr `simular.py pago` y abrir **Mis pagos**: **espera** ("Procesando el pago"), y a los 10 segundos, **confirmación** sin tocar nada.
4. Correr `simular.py pago --rechazar`: **rechazo**, con el enlace para elegir otro medio.
5. Tocar **Dar de baja** y después **Cancelar**: **cancelación**.
6. Apagar la API (`docker compose stop m7-api`) y entrar a **Mis medios de pago**: **error**, con la cuenta regresiva. Prenderla (`docker compose start m7-api`): **recuperación**, la pantalla vuelve sola.
7. Correr `simular.py liquidacion`, salir y entrar como `conductor-prueba`: el saldo y la liquidación.

## Sin Docker, para cambiarla

Con Node 22 y M7 y Keycloak levantados con Docker:

```bash
cd m7-pantalla
npm install
npm start       # abre http://localhost:3000 y se recarga sola con cada cambio
npm test        # las pruebas
```

Dónde están Keycloak y M7 se cambia con las variables `REACT_APP_KEYCLOAK_URL`, `REACT_APP_KEYCLOAK_REALM`, `REACT_APP_KEYCLOAK_CLIENT_ID` y `REACT_APP_M7_URL` (ver `src/config.js`).

## Pruebas

`npm test` corre 24 pruebas: cómo se explica cada error de M7, qué significa cada estado de un pago y los recorridos de **Mis medios de pago** y **Mis pagos** (espera, confirmación, rechazo, cancelación, error y recuperación), con M7 simulado. GitHub las corre en cada cambio, construye la pantalla y su imagen.

## Estructura

```text
src/index.js             inicia sesión en Keycloak y dibuja la pantalla (como el ejemplo de la cátedra)
src/App.js               el menú y las páginas
src/App.css              los estilos: primero para el celular, después para pantallas anchas
src/keycloak.js          la conexión con Keycloak (M1)
src/config.js            dónde están Keycloak y M7
src/services/api.js      axios: renueva el token y lo manda en cada llamada (como el ejemplo de la cátedra)
src/services/m7.js       las rutas de M7 que usa la pantalla
src/services/errores.js  qué decirle a la persona ante cada error
src/services/sesion.js   quién inició sesión y con qué rol
src/services/pasarelaSimulada.js  el token de la tarjeta (la pasarela es simulada)
src/hooks/               la espera, el reintento automático y la actualización sola
src/components/          los avisos de cada estado, la confirmación y las etiquetas
src/pages/               Inicio, Medios de pago, Mis pagos, Detalle del pago, Liquidaciones y Perfil
keycloak/configurar.sh   lo que se agrega al Keycloak local
demo/simular.py          simula a M6, a la pasarela y a los operadores para la demo
Dockerfile, nginx.conf   la imagen: construye con Node y sirve con nginx
```
