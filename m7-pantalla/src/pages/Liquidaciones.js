import { useCallback, useState } from "react";
import Aviso from "../components/Aviso";
import AvisoDeError from "../components/AvisoDeError";
import { Etiqueta } from "../components/EstadoPago";
import Paginas from "../components/Paginas";
import { useCarga } from "../hooks/useCarga";
import { listarLiquidaciones, obtenerSaldo } from "../services/m7";
import { fecha, pesos } from "../services/formato";

// Qué significa cada estado de una liquidación (EstadoLiquidacion del contrato).
const ESTADO_DE_LA_LIQUIDACION = {
  pendiente: { tipo: "espera", etiqueta: "Esperando la transferencia" },
  transferida: { tipo: "confirmacion", etiqueta: "Transferida" },
  anulada: { tipo: "cancelacion", etiqueta: "Anulada" },
};

// Mis liquidaciones (RF-7.8): el saldo del conductor y lo que se le liquidó.
export default function Liquidaciones() {
  const [pagina, setPagina] = useState(0);
  const cargar = useCallback(async () => {
    const [saldo, liquidaciones] = await Promise.all([obtenerSaldo(), listarLiquidaciones({ page: pagina })]);
    return { saldo, liquidaciones };
  }, [pagina]);
  const carga = useCarga(cargar);
  const saldo = carga.datos?.saldo;
  const lista = carga.datos?.liquidaciones.items || [];

  return (
    <section>
      <h1>Mis liquidaciones</h1>
      <p className="bajada">Lo que ganaste con tus viajes, lo que falta liquidar y lo que ya te transferimos.</p>

      {carga.cargando && !carga.datos && <Aviso tipo="espera" titulo="Buscando tu saldo…" />}
      {carga.error && (
        <AvisoDeError error={carga.error} alReintentar={carga.recargar} segundos={carga.segundos} reintentando={carga.cargando} />
      )}

      {saldo && (
        <div className="grilla saldos">
          <div className="tarjeta">
            <p className="tenue">Por liquidar</p>
            <p className="cifra">{pesos(saldo.saldo_pendiente_liquidar)}</p>
            <p className="tenue">Viajes cobrados que todavía no están en una liquidación (antes de la comisión).</p>
          </div>
          <div className="tarjeta">
            <p className="tenue">Liquidado, por transferir</p>
            <p className="cifra">{pesos(saldo.liquidado_pendiente_transferir)}</p>
          </div>
          <div className="tarjeta">
            <p className="tenue">Ya transferido</p>
            <p className="cifra">{pesos(saldo.total_transferido)}</p>
          </div>
        </div>
      )}

      {carga.datos && (
        <>
          <h2>Liquidaciones</h2>
          {lista.length === 0 && (
            <div className="tarjeta vacia">
              <p>Todavía no tenés liquidaciones. Las genera un operador con tus viajes cobrados.</p>
            </div>
          )}
          <ul className="lista">
            {lista.map((liquidacion) => (
              <Liquidacion key={liquidacion.id} liquidacion={liquidacion} />
            ))}
          </ul>
          <Paginas
            pagina={pagina}
            totalPaginas={carga.datos.liquidaciones.total_paginas}
            alCambiar={setPagina}
            cargando={carga.cargando}
          />
        </>
      )}
    </section>
  );
}

function Liquidacion({ liquidacion }) {
  const estado = ESTADO_DE_LA_LIQUIDACION[liquidacion.estado] || { tipo: "error", etiqueta: liquidacion.estado };
  const debe = liquidacion.monto_neto < 0;
  return (
    <li className="tarjeta">
      <div className="medio-cabeza">
        <div>
          <p className="medio-nombre">
            Del {fecha(liquidacion.periodo_desde)} al {fecha(liquidacion.periodo_hasta)}
          </p>
          <p className="tenue">
            {liquidacion.pago_ids.length} {liquidacion.pago_ids.length === 1 ? "viaje" : "viajes"}
          </p>
        </div>
        <Etiqueta tipo={estado.tipo}>{estado.etiqueta}</Etiqueta>
      </div>
      <dl className="datos">
        <dt>Cobrado</dt>
        <dd>{pesos(liquidacion.monto_bruto)}</dd>
        <dt>Comisión de la plataforma</dt>
        <dd>− {pesos(liquidacion.comision_plataforma)}</dd>
        <dt>Ya cobrado en efectivo</dt>
        <dd>− {pesos(liquidacion.cobrado_en_efectivo)}</dd>
        <dt>{debe ? "Le debés a la plataforma" : "Te corresponde"}</dt>
        <dd className="cifra-chica">{pesos(Math.abs(liquidacion.monto_neto))}</dd>
      </dl>
      {debe && (
        <p className="tenue">Cobraste en efectivo más de lo que te corresponde después de la comisión.</p>
      )}
      {liquidacion.estado === "transferida" && liquidacion.referencia_transferencia && (
        <p className="tenue">
          Transferencia: <code>{liquidacion.referencia_transferencia}</code>
        </p>
      )}
      {liquidacion.estado === "anulada" && (
        <p className="tenue">Se anuló: sus viajes vuelven a quedar por liquidar.</p>
      )}
    </li>
  );
}
