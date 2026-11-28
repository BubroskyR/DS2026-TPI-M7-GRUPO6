import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import MediosDePago from "./MediosDePago";
import * as m7 from "../services/m7";

// Las pruebas no llaman a M7: cada una dice qué contesta.
jest.mock("../services/m7", () => ({
  listarMediosPago: jest.fn(),
  registrarMedioPago: jest.fn(),
  elegirPredeterminado: jest.fn(),
  darDeBaja: jest.fn(),
}));

const VISA = {
  id: "aaaaaaaa-0000-0000-0000-000000000001",
  tipo: "tarjeta",
  ultimos_4: "4242",
  alias: "Visa del trabajo",
  predeterminado: true,
  creado_en: "2026-11-28T20:00:00Z",
};
const BILLETERA = {
  id: "aaaaaaaa-0000-0000-0000-000000000002",
  tipo: "billetera_virtual",
  predeterminado: false,
  creado_en: "2026-11-28T20:05:00Z",
};

function pagina(items) {
  return { items, page: 0, size: 100, total_elementos: items.length, total_paginas: 1 };
}

const SIN_CONEXION = Object.assign(new Error("Network Error"), { code: "ERR_NETWORK" });

test("espera y después muestra los medios, con el predeterminado marcado", async () => {
  m7.listarMediosPago.mockResolvedValue(pagina([VISA, BILLETERA]));

  render(<MediosDePago />);

  expect(screen.getByText("Buscando tus medios de pago…")).toBeInTheDocument();
  expect(await screen.findByText("Visa del trabajo (•••• 4242)")).toBeInTheDocument();
  expect(screen.getByText("Predeterminado")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Usar para mis viajes" })).toBeInTheDocument();
});

test("agregar una tarjeta: espera, confirmación y la lista actualizada", async () => {
  const usuario = userEvent.setup();
  m7.listarMediosPago.mockResolvedValueOnce(pagina([])).mockResolvedValue(pagina([VISA]));
  let terminar;
  m7.registrarMedioPago.mockReturnValue(new Promise((resolver) => (terminar = resolver)));

  render(<MediosDePago />);
  await usuario.click(await screen.findByRole("button", { name: "Agregar un medio de pago" }));
  await usuario.type(screen.getByLabelText("Últimos 4 números de la tarjeta"), "4242");
  await usuario.type(screen.getByLabelText(/Un nombre para reconocerlo/), "Visa del trabajo");
  await usuario.click(screen.getByRole("button", { name: "Guardar" }));

  // Espera: el botón dice Guardando… y no se puede volver a tocar.
  expect(screen.getByRole("button", { name: "Guardando…" })).toBeDisabled();
  terminar(VISA);

  expect(await screen.findByText(/Guardamos Visa del trabajo \(•••• 4242\)/)).toBeInTheDocument();
  expect(m7.registrarMedioPago).toHaveBeenCalledWith({
    tipo: "tarjeta",
    ultimos4: "4242",
    alias: "Visa del trabajo",
    predeterminado: true,
  });
  expect(await screen.findByText("Visa del trabajo (•••• 4242)")).toBeInTheDocument();
});

test("si se corta la conexión al guardar, el formulario queda completo para reintentar", async () => {
  const usuario = userEvent.setup();
  m7.listarMediosPago.mockResolvedValue(pagina([VISA]));
  m7.registrarMedioPago.mockRejectedValueOnce(SIN_CONEXION).mockResolvedValueOnce(BILLETERA);

  render(<MediosDePago />);
  await usuario.click(await screen.findByRole("button", { name: "Agregar un medio de pago" }));
  await usuario.click(screen.getByLabelText("Billetera virtual"));
  await usuario.click(screen.getByRole("button", { name: "Guardar" }));

  // Error, sin perder lo elegido.
  expect(await screen.findByText("No pudimos conectarnos con M7")).toBeInTheDocument();
  expect(screen.getByText(/No sabemos si llegó a guardarse/)).toBeInTheDocument();
  expect(screen.getByLabelText("Billetera virtual")).toBeChecked();

  // Recuperación: volver a tocar Guardar.
  await usuario.click(screen.getByRole("button", { name: "Guardar" }));
  expect(await screen.findByText(/Guardamos Billetera virtual/)).toBeInTheDocument();
  expect(m7.registrarMedioPago).toHaveBeenCalledTimes(2);
});

test("dar de baja pide confirmación y se puede cancelar", async () => {
  const usuario = userEvent.setup();
  m7.listarMediosPago.mockResolvedValue(pagina([VISA]));
  m7.darDeBaja.mockResolvedValue(undefined);

  render(<MediosDePago />);
  await usuario.click(await screen.findByRole("button", { name: "Dar de baja" }));
  expect(screen.getByText("¿Dar de baja Visa del trabajo (•••• 4242)?")).toBeInTheDocument();
  expect(screen.getByText(/hasta que elijas otro, se pagan en efectivo/)).toBeInTheDocument();

  // Cancelación: no se llama a M7.
  await usuario.click(screen.getByRole("button", { name: "Cancelar" }));
  expect(screen.getByText("No diste de baja ningún medio de pago.")).toBeInTheDocument();
  expect(m7.darDeBaja).not.toHaveBeenCalled();

  // Confirmación.
  await usuario.click(screen.getByRole("button", { name: "Dar de baja" }));
  await usuario.click(screen.getByRole("button", { name: "Sí, dar de baja" }));
  expect(await screen.findByText(/Diste de baja Visa del trabajo/)).toBeInTheDocument();
  expect(m7.darDeBaja).toHaveBeenCalledWith(VISA.id);
});

test("si M7 rechaza el pedido, se ve el motivo", async () => {
  const usuario = userEvent.setup();
  m7.listarMediosPago.mockResolvedValue(pagina([VISA, BILLETERA]));
  m7.elegirPredeterminado.mockRejectedValue({
    response: { status: 404, data: {}, headers: { "x-request-id": "req-1" } },
  });

  render(<MediosDePago />);
  await usuario.click(await screen.findByRole("button", { name: "Usar para mis viajes" }));

  expect(await screen.findByText("No lo encontramos")).toBeInTheDocument();
  expect(screen.getByText("req-1")).toBeInTheDocument();
});

test("si M7 no responde al entrar, lo reintenta solo", async () => {
  jest.useFakeTimers();
  try {
    m7.listarMediosPago.mockRejectedValueOnce(SIN_CONEXION).mockResolvedValue(pagina([VISA]));

    render(<MediosDePago />);
    expect(await screen.findByText("No pudimos conectarnos con M7")).toBeInTheDocument();
    expect(screen.getByText("Lo volvemos a intentar en 5 s.")).toBeInTheDocument();

    await act(async () => {
      jest.advanceTimersByTime(5000);
    });
    expect(await screen.findByText("Visa del trabajo (•••• 4242)")).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByText("No pudimos conectarnos con M7")).not.toBeInTheDocument());
  } finally {
    jest.useRealTimers();
  }
});
