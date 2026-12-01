import { pesos } from "../services/formato";

// Qué significa cada estado de un pago para la persona (RNF-15). Los estados
// son los del contrato: pendiente, aprobado, rechazado, reembolsado y
// reembolsado_parcial.
//
// Devuelve el tipo de aviso, una etiqueta corta, una explicación y, si hace
// falta, qué puede hacer la persona ("medios": ir a sus medios de pago).
export function describirPago(pago) {
  switch (pago.estado) {
    case "pendiente":
      if (!pago.metodo) {
        // Un cargo por cancelación de un cliente sin tarjeta ni billetera.
        return {
          tipo: "espera",
          etiqueta: "Falta un medio de pago",
          explicacion:
            "Para pagar este cargo, agregá una tarjeta o billetera virtual. Apenas la agregues, lo cobramos con ella.",
          accion: "medios",
        };
      }
      return {
        tipo: "espera",
        etiqueta: "Procesando el pago",
        explicacion: "La pasarela de pago todavía no confirmó el cobro. Esta pantalla se actualiza sola.",
      };
    case "aprobado":
      return {
        tipo: "confirmacion",
        etiqueta: "Pago aprobado",
        explicacion:
          pago.metodo === "efectivo"
            ? "Lo pagaste en efectivo al conductor."
            : "La pasarela de pago confirmó el cobro.",
      };
    case "rechazado":
      return {
        tipo: "rechazo",
        etiqueta: "Pago rechazado",
        explicacion:
          "La pasarela de pago no aprobó el cobro y no se te cobró nada. Revisá tu medio de pago o elegí otro para los próximos viajes.",
        accion: "medios",
      };
    case "reembolsado":
      return {
        tipo: "cancelacion",
        etiqueta: "Reembolsado",
        explicacion: `Te devolvimos ${pesos(pago.monto_reembolsado)}, el total del pago.`,
      };
    case "reembolsado_parcial":
      return {
        tipo: "cancelacion",
        etiqueta: "Reembolsado en parte",
        explicacion: `Te devolvimos ${pesos(pago.monto_reembolsado)} de ${pesos(pago.monto)}.`,
      };
    default:
      return { tipo: "error", etiqueta: pago.estado, explicacion: "" };
  }
}

const ICONOS = { espera: "…", confirmacion: "✓", rechazo: "✕", cancelacion: "↩", error: "!" };

// Una etiqueta de color con ícono y texto, para las listas.
export function Etiqueta({ tipo, children }) {
  return (
    <span className={`etiqueta etiqueta-${tipo}`}>
      <span aria-hidden="true">{ICONOS[tipo]}</span> {children}
    </span>
  );
}

export default function EstadoPago({ pago }) {
  const { tipo, etiqueta } = describirPago(pago);
  return <Etiqueta tipo={tipo}>{etiqueta}</Etiqueta>;
}
