import { act, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import MisPagos from "./MisPagos";
import * as m7 from "../services/m7";

jest.mock("../services/m7", () => ({ listarPagos: jest.fn() }));

const PAGO = {
  id: "bbbbbbbb-0000-0000-0000-000000000001",
  concepto: "viaje",
  cliente_id: "11111111-1111-1111-1111-111111111111",
  monto: 2090,
  monto_reembolsado: 0,
  moneda: "ARS",
  metodo: "tarjeta",
  creado_en: "2026-11-28T20:00:00Z",
  actualizado_en: "2026-11-28T20:00:00Z",
};

function pagina(items) {
  return { items, page: 0, size: 10, total_elementos: items.length, total_paginas: 1 };
}

function dibujar() {
  return render(
    <MemoryRouter>
      <MisPagos />
    </MemoryRouter>
  );
}

test("un pago pendiente se actualiza solo hasta que la pasarela lo aprueba", async () => {
  jest.useFakeTimers();
  try {
    m7.listarPagos
      .mockResolvedValueOnce(pagina([{ ...PAGO, estado: "pendiente" }]))
      .mockResolvedValue(pagina([{ ...PAGO, estado: "aprobado" }]));

    dibujar();
    expect(await screen.findByText("Tenés pagos procesándose")).toBeInTheDocument();
    expect(screen.getByText("Procesando el pago")).toBeInTheDocument();

    await act(async () => {
      jest.advanceTimersByTime(5000);
    });

    expect(await screen.findByText(/Se aprobó tu pago de/)).toBeInTheDocument();
    expect(screen.getByText("Pago aprobado")).toBeInTheDocument();
    expect(screen.queryByText("Tenés pagos procesándose")).not.toBeInTheDocument();
  } finally {
    jest.useRealTimers();
  }
});

test("un pago rechazado avisa y ofrece elegir otro medio", async () => {
  jest.useFakeTimers();
  try {
    m7.listarPagos
      .mockResolvedValueOnce(pagina([{ ...PAGO, estado: "pendiente" }]))
      .mockResolvedValue(pagina([{ ...PAGO, estado: "rechazado" }]));

    dibujar();
    await screen.findByText("Tenés pagos procesándose");
    await act(async () => {
      jest.advanceTimersByTime(5000);
    });

    expect(await screen.findByText(/Se rechazó tu pago de/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "elegí otro" })).toHaveAttribute("href", "/medios-de-pago");
  } finally {
    jest.useRealTimers();
  }
});

test("los cargos por cancelación y los reembolsos se ven con su nombre", async () => {
  m7.listarPagos.mockResolvedValue(
    pagina([
      { ...PAGO, id: "c1", concepto: "cargo_cancelacion", estado: "aprobado", monto: 500 },
      { ...PAGO, id: "c2", estado: "reembolsado", monto_reembolsado: 2090 },
    ])
  );

  dibujar();

  expect(await screen.findByText("Cargo por cancelación")).toBeInTheDocument();
  expect(screen.getByText("Reembolsado")).toBeInTheDocument();
});

test("sin pagos, explica cuándo aparecen", async () => {
  m7.listarPagos.mockResolvedValue(pagina([]));

  dibujar();

  expect(await screen.findByText(/Aparecen acá cuando termina un viaje/)).toBeInTheDocument();
});
