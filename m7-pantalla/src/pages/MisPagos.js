import { useCallback, useState } from "react";
import { Link } from "react-router-dom";
import Aviso from "../components/Aviso";
import AvisoDeError from "../components/AvisoDeError";
import EstadoPago from "../components/EstadoPago";
import Paginas from "../components/Paginas";
import { useCarga } from "../hooks/useCarga";
import { useActualizacionPeriodica, usePagosQueSeResolvieron } from "../hooks/useActualizacionPeriodica";
import { listarPagos } from "../services/m7";
import { fechaYHora, NOMBRE_DEL_CONCEPTO, NOMBRE_DEL_METODO, pesos } from "../services/formato";

// Los filtros usan los estados del contrato (EstadoPago).
const FILTROS = [
  ["", "Todos"],
  ["pendiente", "Procesando"],
  ["aprobado", "Aprobados"],
  ["rechazado", "Rechazados"],
  ["reembolsado", "Reembolsados"],
  ["reembolsado_parcial", "Reembolsados en parte"],
];

// Cada cuánto se vuelve a preguntar mientras hay pagos procesándose.
export const ACTUALIZAR_CADA_MS = 5000;

// Mis pagos: los viajes y los cargos por cancelación del cliente, con su estado.
export default function MisPagos() {
  const [pagina, setPagina] = useState(0);
  const [estado, setEstado] = useState("");
  const cargar = useCallback(() => listarPagos({ page: pagina, estado: estado || undefined }), [pagina, estado]);
  const pagos = useCarga(cargar);

  const lista = pagos.datos?.items || [];
  const hayPendientes = lista.some((pago) => pago.estado === "pendiente" && pago.metodo);
  // Espera: mientras la pasarela no contesta, la lista se actualiza sola.
  useActualizacionPeriodica(hayPendientes && !pagos.error, pagos.actualizar, ACTUALIZAR_CADA_MS);
  const resueltos = usePagosQueSeResolvieron(pagos.datos?.items);

  return (
    <section>
      <h1>Mis pagos</h1>
      <p className="bajada">Lo que pagaste por cada viaje, si se aprobó y lo que te devolvimos.</p>

      {resueltos.map((pago) => (
        <AvisoDePagoResuelto key={pago.id} pago={pago} />
      ))}

      <div className="campo filtro">
        <label htmlFor="filtro">Mostrar</label>
        <select
          id="filtro"
          value={estado}
          onChange={(e) => {
            setEstado(e.target.value);
            setPagina(0);
          }}
        >
          {FILTROS.map(([valor, texto]) => (
            <option key={valor} value={valor}>
              {texto}
            </option>
          ))}
        </select>
      </div>

      {pagos.cargando && !pagos.datos && <Aviso tipo="espera" titulo="Buscando tus pagos…" />}
      {pagos.error && (
        <AvisoDeError error={pagos.error} alReintentar={pagos.recargar} segundos={pagos.segundos} reintentando={pagos.cargando} />
      )}
      {hayPendientes && !pagos.error && (
        <Aviso tipo="espera" titulo="Tenés pagos procesándose">
          <p>La pasarela de pago todavía no los confirmó. Esta lista se actualiza sola cada 5 segundos.</p>
        </Aviso>
      )}

      {pagos.datos && lista.length === 0 && (
        <div className="tarjeta vacia">
          <p>{estado ? "No tenés pagos en este estado." : "Todavía no tenés pagos. Aparecen acá cuando termina un viaje."}</p>
        </div>
      )}

      <ul className="lista">
        {lista.map((pago) => (
          <li key={pago.id}>
            <Link to={`/pagos/${pago.id}`} className="tarjeta pago">
              <div>
                <p className="pago-concepto">{NOMBRE_DEL_CONCEPTO[pago.concepto] || pago.concepto}</p>
                <p className="tenue">
                  {fechaYHora(pago.creado_en)}
                  {pago.metodo ? ` · ${NOMBRE_DEL_METODO[pago.metodo]}` : ""}
                </p>
              </div>
              <div className="pago-derecha">
                <p className="pago-monto">{pesos(pago.monto)}</p>
                <EstadoPago pago={pago} />
              </div>
            </Link>
          </li>
        ))}
      </ul>

      {pagos.datos && (
        <Paginas pagina={pagina} totalPaginas={pagos.datos.total_paginas} alCambiar={setPagina} cargando={pagos.cargando} />
      )}
    </section>
  );
}

// Confirmación o rechazo apenas la pasarela le contesta a M7.
export function AvisoDePagoResuelto({ pago }) {
  if (pago.estado === "aprobado") {
    return (
      <Aviso tipo="confirmacion" titulo={`Se aprobó tu pago de ${pesos(pago.monto)}`} mostrar>
        <p>La pasarela de pago confirmó el cobro.</p>
      </Aviso>
    );
  }
  if (pago.estado === "rechazado") {
    return (
      <Aviso tipo="rechazo" titulo={`Se rechazó tu pago de ${pesos(pago.monto)}`} mostrar>
        <p>
          No se te cobró nada. Revisá tu medio de pago o <Link to="/medios-de-pago">elegí otro</Link> para los
          próximos viajes.
        </p>
      </Aviso>
    );
  }
  return null;
}
