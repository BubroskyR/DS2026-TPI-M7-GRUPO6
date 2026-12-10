# M7 junto con el M8 del Grupo 7

Cómo levantar M7 y el M8 (Notificaciones) del [Grupo 7](https://github.com/FRRe-DS/2026-07-TPI) en la misma computadora y comprobar que M7 le avisa los pagos y los reembolsos ([Avisos a M8](../README.md#avisos-a-m8)).

## Con un comando (Linux y Mac)

Desde la carpeta del repo, con el `.env` de M7 ya completo (como para la demo):

```bash
./integracion/con-m8-grupo7.sh
```

Termina con `Funcionó: M8 recibió los 2 avisos de M7.` La primera vez tarda unos 15 minutos, porque arma las imágenes y baja .NET para M8.

| Comando | Qué hace |
| --- | --- |
| `./integracion/con-m8-grupo7.sh` | Levanta los dos y hace la prueba |
| `./integracion/con-m8-grupo7.sh levantar` | Solo levanta los dos |
| `./integracion/con-m8-grupo7.sh probar` | Solo la prueba: un pago, un reembolso, los logs y los comprobantes de M8 |
| `./integracion/con-m8-grupo7.sh apagar` | Apaga M8 y deja M7 como dice su `.env` |
| `... --sin-armar` | No vuelve a armar las imágenes: más rápido y sin internet, si ya se armaron una vez |

Qué hace el script, en orden:

1. Levanta M7 con `AVISAR_A_M8=true`, `M8_URL=http://host.docker.internal:8088` y el cliente `grupo-06`, con la clave que lee del realm de la cátedra (`contratos/keycloak/realm-config/ds-2026-realm.json`). El `.env` no cambia: esos valores son solo para ese arranque. Agrega `integracion/con-m8-grupo7.compose.yml`, que le enseña a M7 el nombre `host.docker.internal` (Docker en Linux no lo trae).
2. Espera a que responda Keycloak, en el puerto 8080. El M8 del Grupo 7 no trae Keycloak propio: usa este, y por eso se levanta después.
3. Baja el repo del Grupo 7 en `../2026-07-TPI` si no está (otra carpeta: `CARPETA_M8=/ruta ./integracion/con-m8-grupo7.sh`). En esa copia mueve su RabbitMQ a los puertos 5673 y 15673, porque 5672 y 15672 son los de M7, y le crea un `.env` si no tiene. No actualiza ese repo: para traer lo último del Grupo 7, `git -C ../2026-07-TPI pull` antes.
4. Levanta M8 y espera a que esté sano. Su Swagger queda en http://localhost:8088.
5. Hace un pago de un viaje y un reembolso con `m7-pantalla/demo/simular.py`, y muestra lo que anotaron M7 y M8 y los comprobantes que armó M8 (los pide con el cliente `grupo-07`, que en el compose del Grupo 7 hace de operador).

## En Windows

El script no corre en PowerShell. Con Docker Desktop, los mismos pasos a mano:

1. En el `.env` de M7: `AVISAR_A_M8=true`, `M8_URL=http://host.docker.internal:8088`, `M8_CLIENT_ID=grupo-06` y `M8_CLIENT_SECRET` con el `secret` de `grupo-06` del realm (`Select-String -Path contratos\keycloak\realm-config\ds-2026-realm.json -Pattern '"clientId": "grupo-06"' -Context 0,5`). Docker Desktop ya conoce `host.docker.internal`.
2. `docker compose up --build -d` en M7 y esperar 1 minuto.
3. `git config --global core.autocrlf input` y clonar el Grupo 7 al lado. En su `docker-compose.yml`, cambiar `"5672:5672"` por `"5673:5672"` y `"15672:15672"` por `"15673:15672"`. Crear su `.env` con `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_PORT=5433`, `RABBITMQ_USER`, `RABBITMQ_PASSWORD` y `API_PORT=8088`.
4. `docker compose up --build -d` en la carpeta del Grupo 7.
5. En M7: `python m7-pantalla/demo/simular.py pago` y `python m7-pantalla/demo/simular.py reembolso`, y en los logs de `m7-api` buscar `M8 recibió el aviso`.

## Si algo falla

| Qué se ve | Qué pasa | Qué hacer |
| --- | --- | --- |
| `port is already allocated` al levantar M8 | Otro programa usa ese puerto, casi siempre el RabbitMQ de M7 | Revisar que el `docker-compose.yml` del Grupo 7 diga `"5673:5672"` y `"15673:15672"` |
| En M7: `No se pudo avisar ... ConnectionError` | M7 no encuentra a M8 | Que M8 esté sano (`docker ps`) y, en Linux, que M7 se haya levantado con el script |
| En M7: `No se pudo avisar ... HTTPError` | Keycloak no le dio el token a M7 | La clave de `grupo-06` no es la del realm que levantó M7 |
| En M7: `M8 respondió 401` | M8 no reconoce el token | M7 tiene que estar levantado antes que M8: `docker restart m8-notificaciones-api` |
| En M7 no aparece `avisos_m8` | El aviso está apagado | Levantar M7 con el script, o con `AVISAR_A_M8=true` en el `.env` |
| `simular.py` dice `¿Está levantado docker compose?` | Keycloak todavía arranca | Esperar 1 minuto y repetir |
