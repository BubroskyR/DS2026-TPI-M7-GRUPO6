import { useState } from "react";
import Aviso from "../components/Aviso";
import AvisoDeError from "../components/AvisoDeError";
import Confirmar from "../components/Confirmar";
import { useCarga } from "../hooks/useCarga";
import { useEnvio } from "../hooks/useEnvio";
import { darDeBaja, elegirPredeterminado, listarMediosPago, registrarMedioPago } from "../services/m7";
import { fecha, NOMBRE_DEL_METODO } from "../services/formato";

// "Visa del trabajo (•••• 1234)", "Tarjeta •••• 1234", "Billetera virtual".
export function nombreDelMedio(medio) {
  const tipo = NOMBRE_DEL_METODO[medio.tipo] || medio.tipo;
  const digitos = medio.ultimos_4 ? `•••• ${medio.ultimos_4}` : "";
  if (medio.alias) return digitos ? `${medio.alias} (${digitos})` : medio.alias;
  return digitos ? `${tipo} ${digitos}` : tipo;
}

// Mis medios de pago (RF-7.2): agregar, elegir el predeterminado y dar de baja.
export default function MediosDePago() {
  const medios = useCarga(listarMediosPago);
  const envio = useEnvio();
  const [agregando, setAgregando] = useState(false);
  // El medio que la persona quiere dar de baja, mientras confirma.
  const [paraDarDeBaja, setParaDarDeBaja] = useState(null);

  async function guardar(datos) {
    // M7 no protege el alta con Idempotency-Key: si no llega la respuesta, no
    // se reintenta sola (podría quedar repetido). Por eso noRepetible.
    const salioBien = await envio.enviar(
      () => registrarMedioPago(datos),
      `Guardamos ${nombreDelMedio({ tipo: datos.tipo, ultimos_4: datos.ultimos4, alias: datos.alias })}.${
        datos.predeterminado ? " Desde ahora cobramos tus viajes con este medio." : ""
      }`,
      { noRepetible: true }
    );
    if (salioBien) setAgregando(false);
    // Siempre se vuelve a pedir la lista: si salió bien, aparece el nuevo; si
    // se cortó la conexión, la persona ve si llegó a guardarse.
    medios.recargar();
  }

  function cancelarAlta() {
    setAgregando(false);
    envio.cancelar("No agregaste ningún medio de pago.");
  }

  async function hacerPredeterminado(medio) {
    setParaDarDeBaja(null);
    await envio.enviar(
      () => elegirPredeterminado(medio.id),
      `Listo: desde ahora cobramos tus viajes con ${nombreDelMedio(medio)}.`
    );
    medios.recargar();
  }

  async function confirmarBaja() {
    const medio = paraDarDeBaja;
    const salioBien = await envio.enviar(
      () => darDeBaja(medio.id),
      medio.predeterminado
        ? `Diste de baja ${nombreDelMedio(medio)}. Era el que usábamos para cobrar: hasta que elijas otro, tus viajes se pagan en efectivo.`
        : `Diste de baja ${nombreDelMedio(medio)}.`
    );
    if (salioBien) setParaDarDeBaja(null);
    medios.recargar();
  }

  function cancelarBaja() {
    setParaDarDeBaja(null);
    envio.cancelar("No diste de baja ningún medio de pago.");
  }

  const lista = medios.datos?.items || [];

  return (
    <section>
      <h1>Mis medios de pago</h1>
      <p className="bajada">Con el predeterminado cobramos tus viajes. Si no tenés ninguno, se pagan en efectivo.</p>

      <ResultadoDelEnvio envio={envio} />

      {medios.cargando && !medios.datos && <Aviso tipo="espera" titulo="Buscando tus medios de pago…" />}
      {medios.error && (
        <AvisoDeError
          error={medios.error}
          alReintentar={medios.recargar}
          segundos={medios.segundos}
          reintentando={medios.cargando}
        />
      )}

      {medios.datos && lista.length === 0 && (
        <div className="tarjeta vacia">
          <p>Todavía no tenés medios de pago. Mientras no agregues uno, tus viajes se pagan en efectivo.</p>
        </div>
      )}

      <ul className="lista">
        {lista.map((medio) => (
          <li key={medio.id} className="tarjeta medio">
            <div className="medio-cabeza">
              <div>
                <p className="medio-nombre">{nombreDelMedio(medio)}</p>
                <p className="tenue">
                  {NOMBRE_DEL_METODO[medio.tipo]} · Agregado el {fecha(medio.creado_en.slice(0, 10))}
                </p>
              </div>
              {medio.predeterminado && <span className="etiqueta etiqueta-confirmacion">Predeterminado</span>}
            </div>

            {paraDarDeBaja?.id === medio.id ? (
              <Confirmar
                pregunta={`¿Dar de baja ${nombreDelMedio(medio)}?`}
                detalle={
                  medio.predeterminado
                    ? "Es el que usamos para cobrar tus viajes: hasta que elijas otro, se pagan en efectivo. Los pagos que ya hiciste no cambian."
                    : "Los pagos que ya hiciste con este medio no cambian."
                }
                textoSi="Sí, dar de baja"
                textoEnviando="Dando de baja…"
                enviando={envio.enviando}
                alConfirmar={confirmarBaja}
                alCancelar={cancelarBaja}
              />
            ) : (
              <div className="botones">
                {!medio.predeterminado && (
                  <button
                    type="button"
                    className="boton secundario"
                    onClick={() => hacerPredeterminado(medio)}
                    disabled={envio.enviando}
                  >
                    Usar para mis viajes
                  </button>
                )}
                <button
                  type="button"
                  className="boton secundario"
                  onClick={() => {
                    envio.limpiar();
                    setParaDarDeBaja(medio);
                  }}
                  disabled={envio.enviando}
                >
                  Dar de baja
                </button>
              </div>
            )}
          </li>
        ))}
      </ul>

      {agregando ? (
        <FormularioMedio
          enviando={envio.enviando}
          esElPrimero={medios.datos && lista.length === 0}
          alGuardar={guardar}
          alCancelar={cancelarAlta}
        />
      ) : (
        <button
          type="button"
          className="boton"
          onClick={() => {
            envio.limpiar();
            setAgregando(true);
          }}
        >
          Agregar un medio de pago
        </button>
      )}
    </section>
  );
}

// El resultado del último cambio: confirmación, cancelación, rechazo o error.
function ResultadoDelEnvio({ envio }) {
  if (envio.fase === "hecho") {
    return <Aviso tipo="confirmacion" titulo={envio.mensaje} mostrar />;
  }
  if (envio.fase === "cancelado") {
    return <Aviso tipo="cancelacion" titulo={envio.mensaje} mostrar />;
  }
  if (envio.fase === "error") {
    return <AvisoDeError error={{ ...envio.error, reintentar: false }} mostrar />;
  }
  return null;
}

// El formulario guarda lo que escribió la persona aunque M7 falle: para
// reintentar, alcanza con volver a tocar Guardar (la recuperación de la RNF-15).
function FormularioMedio({ enviando, esElPrimero, alGuardar, alCancelar }) {
  const [tipo, setTipo] = useState("tarjeta");
  const [ultimos4, setUltimos4] = useState("");
  const [alias, setAlias] = useState("");
  const [predeterminado, setPredeterminado] = useState(false);

  function alEnviar(evento) {
    evento.preventDefault();
    alGuardar({
      tipo,
      ultimos4: tipo === "tarjeta" ? ultimos4 : undefined,
      alias: alias.trim(),
      predeterminado: predeterminado || Boolean(esElPrimero),
    });
  }

  return (
    <form className="tarjeta formulario" onSubmit={alEnviar} aria-label="Agregar un medio de pago">
      <h2>Agregar un medio de pago</h2>

      <fieldset className="campo">
        <legend>¿Qué querés agregar?</legend>
        <div className="opciones">
          {["tarjeta", "billetera_virtual", "efectivo"].map((opcion) => (
            <label key={opcion} className="opcion">
              <input
                type="radio"
                name="tipo"
                value={opcion}
                checked={tipo === opcion}
                onChange={() => setTipo(opcion)}
                disabled={enviando}
              />
              {NOMBRE_DEL_METODO[opcion]}
            </label>
          ))}
        </div>
      </fieldset>

      {tipo === "tarjeta" && (
        <div className="campo">
          <label htmlFor="ultimos4">Últimos 4 números de la tarjeta</label>
          <input
            id="ultimos4"
            inputMode="numeric"
            autoComplete="off"
            pattern="[0-9]{4}"
            maxLength={4}
            required
            title="Los 4 números del final de la tarjeta"
            value={ultimos4}
            onChange={(e) => setUltimos4(e.target.value.replace(/\D/g, ""))}
            disabled={enviando}
          />
          <p className="tenue">
            El número completo lo recibe solo la pasarela de pago: nosotros guardamos estos 4 números para que
            reconozcas la tarjeta.
          </p>
        </div>
      )}

      <div className="campo">
        <label htmlFor="alias">Un nombre para reconocerlo (opcional)</label>
        <input
          id="alias"
          maxLength={50}
          placeholder="Por ejemplo: Visa del trabajo"
          value={alias}
          onChange={(e) => setAlias(e.target.value)}
          disabled={enviando}
        />
      </div>

      <label className="casilla">
        <input
          type="checkbox"
          checked={predeterminado || esElPrimero}
          onChange={(e) => setPredeterminado(e.target.checked)}
          disabled={enviando || esElPrimero}
        />
        <span>
          Usarlo para cobrar mis viajes
          {esElPrimero && <span className="tenue"> (es el primero, así que queda como predeterminado)</span>}
        </span>
      </label>

      <div className="botones">
        <button type="submit" className="boton" disabled={enviando}>
          {enviando ? "Guardando…" : "Guardar"}
        </button>
        <button type="button" className="boton secundario" onClick={alCancelar} disabled={enviando}>
          Cancelar
        </button>
      </div>
    </form>
  );
}
