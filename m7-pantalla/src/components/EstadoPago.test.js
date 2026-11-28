import { describirPago } from "./EstadoPago";

const PAGO = { monto: 2090, monto_reembolsado: 0, metodo: "tarjeta" };

test("cada estado del contrato tiene su estado de la RNF-15", () => {
  expect(describirPago({ ...PAGO, estado: "pendiente" }).tipo).toBe("espera");
  expect(describirPago({ ...PAGO, estado: "aprobado" }).tipo).toBe("confirmacion");
  expect(describirPago({ ...PAGO, estado: "rechazado" }).tipo).toBe("rechazo");
  expect(describirPago({ ...PAGO, estado: "reembolsado" }).tipo).toBe("cancelacion");
  expect(describirPago({ ...PAGO, estado: "reembolsado_parcial" }).tipo).toBe("cancelacion");
});

test("un rechazo lleva a los medios de pago", () => {
  expect(describirPago({ ...PAGO, estado: "rechazado" }).accion).toBe("medios");
});

test("un cargo sin medio de pago pide agregar uno", () => {
  const estado = describirPago({ ...PAGO, estado: "pendiente", metodo: undefined });

  expect(estado.etiqueta).toBe("Falta un medio de pago");
  expect(estado.accion).toBe("medios");
});

test("un reembolso parcial dice cuánto se devolvió", () => {
  const estado = describirPago({ ...PAGO, estado: "reembolsado_parcial", monto_reembolsado: 500 });

  expect(estado.explicacion).toMatch(/500,00/);
  expect(estado.explicacion).toMatch(/2\.090,00/);
});
