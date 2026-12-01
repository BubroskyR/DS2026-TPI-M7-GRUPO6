# 0004. La pantalla del cliente se hace con React y keycloak-js, como el ejemplo de la cátedra

- **Estado:** aceptada
- **Fecha:** 28/11/2026
- **Grupo:** Grupo 6, módulo M7 (Tarifas, Pagos y Liquidaciones)

## Contexto

RNF-15 (TP3) pide un "cliente responsivo con estados claros de espera, confirmación, rechazo, cancelación, error y recuperación". En M7 eso es lo que ve la persona de sus pagos: el cliente, sus medios de pago y sus pagos; el conductor, sus liquidaciones.

La consigna no dice con qué hacerlo, ni si cada grupo hace la pantalla de su módulo. Se lo preguntamos a la cátedra. El único ejemplo de la cátedra con pantalla es `stock-frontend/stock-ui` de [2025-TPI-ejemplo](https://github.com/FRRe-DS/2025-TPI-ejemplo).

## Decisión

Una aplicación React en `m7-pantalla/`, con lo mismo que el ejemplo de la cátedra: `react-scripts`, `keycloak-js` para iniciar sesión, `axios` con el token renovado antes de cada llamada y `react-router-dom` con un `PrivateRoute`. Solo llama a rutas que M7 ya tiene. En Docker, nginx sirve la pantalla construida en http://localhost:3000.

Para que el navegador pueda llamar a M7, la API permite las páginas de `CORS_ORIGENES` (http://localhost:3000 en `docker-compose.yml`). Las listas de pagos y de liquidaciones pasan a ir de la más nueva a la más vieja, como ya iban los medios de pago, para que la pantalla muestre primero lo último.

El realm de la cátedra todavía no tiene los permisos de M7, ni roles de persona, ni usuarios con esos roles, ni un cliente para el navegador. Mientras la cátedra no los agregue, el servicio `keycloak-pantalla` de `docker-compose.yml` los agrega al Keycloak local, sin cambiar el archivo del realm.

## Por qué

| Necesidad | Cómo la cubre |
| --- | --- |
| Seguir a la cátedra | Las mismas librerías y la misma forma de iniciar sesión y de mandar el token que su ejemplo |
| Espera | Rueda mientras M7 contesta, botones bloqueados mientras se envía, y los pagos pendientes se actualizan solos cada 5 segundos |
| Confirmación y rechazo | Un aviso apenas la pasarela contesta: "Se aprobó tu pago" o "Se rechazó tu pago", con qué hacer |
| Cancelación | Se confirma antes de dar de baja, y se puede cancelar. Cargos por cancelación y reembolsos con su color |
| Error | Cada error de M7 (problem+json) se explica en castellano, con el `X-Request-Id` para buscarlo en los logs (RNF-14) |
| Recuperación | Reintento automático con cuenta regresiva (respeta `Retry-After`), reintento a mano, el formulario no pierde lo escrito y volver a iniciar sesión si venció |
| Responsiva | Estilos pensados primero para el celular: botones de 44 px, una columna, y más columnas en pantallas anchas |
| Datos de tarjeta (RNF-19) | La pantalla manda a M7 solo el token de la pasarela y los últimos 4 números, nunca el número completo |

## Alternativas consideradas

- **Vite en lugar de `react-scripts`:** es lo que hoy recomienda React, pero el ejemplo de la cátedra usa `react-scripts`, y así el grupo sigue un solo ejemplo.
- **Que la pantalla use el cliente `grupo-06`:** tiene clave (`client-secret`), y un navegador no puede guardarla sin que cualquiera la vea.
- **Probar la pantalla con `AUTH_DISABLED=true`:** M7 no sabría quién es la persona, y no se vería que un cliente solo ve lo suyo.

## Consecuencias

- Hay que agregar `CLAVE_USUARIOS_PRUEBA` al `.env`.
- Cuando la cátedra agregue al realm los permisos, los roles y un cliente para el navegador, `keycloak-pantalla` deja de hacer falta. Si el cliente se llama distinto, se cambia `REACT_APP_KEYCLOAK_CLIENT_ID`.
- La pasarela es simulada: el token de la tarjeta lo inventa la pantalla (`src/services/pasarelaSimulada.js`) y el aviso de la pasarela lo manda `demo/simular.py`.
- La dirección de Keycloak y de M7 queda escrita en la pantalla al construirla. Para publicarla en la nube (RNF-18) hay que construirla con las direcciones de allá.
