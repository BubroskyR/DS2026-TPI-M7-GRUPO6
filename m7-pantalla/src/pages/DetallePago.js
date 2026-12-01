import { useCallback, useMemo } from "react";
import { Link, useParams } from "react-router-dom";
import Aviso from "../components/Aviso";
import AvisoDeError from "../components/AvisoDeError";
import { describirPago } from "../components/EstadoPago";
import { useCarga } from "../hooks/useCarga";
import { useActualizacionPeriodica, usePagosQueSeResolvieron } from "../hooks/useActualizacionPeriodica";
import { listarMovimientos, listarReembolsos, obtenerPago } from "../services/m7";
import { fechaYHora, NOMBRE_DEL_CONCEPTO, NOMBRE_DEL_METODO, pesos } from "../services/formato";
import { ACTUALIZAR_CADA_MS, AvisoDePagoResuelto } from "./MisPagos";

// Los tipos de movimiento del contrato (TipoMovimiento), contados para la persona.
const QUE_PASO = {
  registro: "Se registró el pago",
  aprobacion: "Se aprobó el pago",
  rechazo: "Se rechazó el pago",
  reembolso: "Te devolvimos plata",
};

// El detalle de un pago: su estado, sus datos, su historial (RF-7.7) y sus reembolsos.
export default function DetallePago() {
  const { pagoId } = useParams();
  const cargar = useCallback(async () => {
    const [pago, movimientos, reembolsos] = await Promise.all([
      obtenerPago(pagoId),
      listarMovimientos(pagoId),
      listarReembolsos(pagoId),
    ]);
    return { pago, movimientos: movimientos.items, reembolsos: reembolsos.items };
  }, [pagoId]);
  const carga = useCarga(cargar);
  const pago = carga.datos?.pago;

  const procesando = pago?.estado === "pendiente" && Boolean(pago.metodo);
  useActualizacionPeriodica(procesando && !carga.error, carga.actualizar, ACTUALIZAR_CADA_MS);
  const comoLista = useMemo(() => (pago ? [pago] : undefined), [pago]);
  const resueltos = usePagosQueSeResolvieron(comoLista);

  return (
    <section>
      <p>
        <Link to="/pagos">← Volver a mis pagos</Link>
      </p>
      <h1>{pago ? `${NOMBRE_DEL_CONCEPTO[pago.concepto] || pago.concepto} de ${pesos(pago.monto)}` : "Detalle del pago"}</h1>

      {carga.cargando && !carga.datos && <Aviso tipo="espera" titulo="Buscando el pago…" />}
      {carga.error && (
        <AvisoDeError error={carga.error} alReintentar={carga.recargar} segundos={carga.segundos} reintentando={carga.cargando} />
      )}

      {resueltos.length > 0 ? <AvisoDePagoResuelto pago={resueltos[0]} /> : pago && <EstadoGrande pago={pago} />}

      {pago && (
        <>
          <div className="tarjeta">
            <dl className="datos">
              <dt>Fecha</dt>
              <dd>{fechaYHora(pago.creado_en)}</dd>
              <dt>Monto</dt>
              <dd>{pesos(pago.monto)}</dd>
              <dt>Medio de pago</dt>
              <dd>{pago.metodo ? NOMBRE_DEL_METODO[pago.metodo] : "Todavía ninguno"}</dd>
              {pago.monto_reembolsado > 0 && (
                <>
                  <dt>Te devolvimos</dt>
                  <dd>{pesos(pago.monto_reembolsado)}</dd>
                </>
              )}
              {pago.referencia_externa && (
                <>
                  <dt>Operación de la pasarela</dt>
                  <dd>
                    <code>{pago.referencia_externa}</code>
                  </dd>
                </>
              )}
            </dl>
          </div>

          <h2>Qué pasó con este pago</h2>
          <ol className="historial">
            {carga.datos.movimientos.map((movimiento) => (
              <li key={movimiento.id}>
                <p className="historial-que">
                  {QUE_PASO[movimiento.tipo] || movimiento.tipo}
                  {movimiento.tipo === "reembolso" ? `: ${pesos(movimiento.monto)}` : ""}
                </p>
                <p className="tenue">
                  {fechaYHora(movimiento.fecha)}
                  {movimiento.detalle ? ` · ${movimiento.detalle}` : ""}
                </p>
              </li>
            ))}
          </ol>

          {carga.datos.reembolsos.length > 0 && (
            <>
              <h2>Reembolsos</h2>
              <ul className="lista">
                {carga.datos.reembolsos.map((reembolso) => (
                  <li key={reembolso.id} className="tarjeta">
                    <p className="pago-monto">{pesos(reembolso.monto)}</p>
                    <p className="tenue">
                      {fechaYHora(reembolso.creado_en)} · {reembolso.motivo}
                    </p>
                  </li>
                ))}
              </ul>
            </>
          )}
        </>
      )}
    </section>
  );
}

// El estado actual del pago, grande y con lo que la persona puede hacer.
function EstadoGrande({ pago }) {
  const { tipo, etiqueta, explicacion, accion } = describirPago(pago);
  return (
    <Aviso tipo={tipo} titulo={etiqueta}>
      <p>{explicacion}</p>
      {accion === "medios" && (
        <p>
          <Link to="/medios-de-pago">Ir a mis medios de pago</Link>
        </p>
      )}
    </Aviso>
  );
}
