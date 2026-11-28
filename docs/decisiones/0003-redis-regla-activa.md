# 0003. Redis guarda la regla de tarifa activa para las estimaciones

- **Estado:** aceptada
- **Fecha:** 28/11/2026
- **Grupo:** Grupo 6, módulo M7 (Tarifas, Pagos y Liquidaciones)

## Contexto

RNF-11 pide Redis para administrar estado efímero, con vencimiento (TTL) e invalidación cuando corresponda.

La estimación (RF-7.1) es lo que más se le pide a M7: M5 y M9 la piden antes de confirmar cada viaje. Siempre usa la regla activa del tipo de vehículo, que casi nunca cambia: solo cuando un operador crea o modifica una regla.

## Decisión

La estimación busca la regla activa primero en Redis (clave `m7:regla-activa:<tipo>`). Si no está, la lee de la base y la guarda por `CACHE_REGLA_SEGUNDOS` (60 de fábrica). Cuando un operador crea o cambia una regla, M7 borra la guardada de ese tipo de vehículo.

Solo la estimación usa Redis. La tarifa final y el cargo por cancelación, que son cobros, siempre leen la regla de la base.

## Por qué

| Necesidad | Cómo la cubre |
| --- | --- |
| Vencimiento (RNF-11) | Cada regla guardada vence sola a los 60 segundos |
| Invalidación (RNF-11) | Crear o cambiar una regla la borra de Redis en el acto |
| Sin cobrar con una regla vieja | La tarifa final y los cargos no usan la caché |
| Sin bloqueos (RNF-13) | Si Redis no contesta en medio segundo, M7 usa la base y no vuelve a probar Redis por 30 segundos. Sin `REDIS_URL`, funciona sin caché |

## Alternativas consideradas

- **Guardar las `Idempotency-Key` en Redis con vencimiento:** la respuesta guardada de un cobro tiene que estar en la misma transacción que el cobro, y eso solo lo da PostgreSQL.
- **Guardar las estimaciones:** el contrato dice que la estimación no se guarda.

## Consecuencias

- Si una estimación lee la regla vieja justo mientras un operador la cambia, puede guardarla en Redis. En el peor caso, esa regla vieja se usa para estimar hasta que vence, 60 segundos.
- Las pruebas usan un Redis de verdad si está `PRUEBAS_REDIS_URL` (en GitHub Actions) y uno en memoria si no.
