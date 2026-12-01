import { explicarError } from "./errores";

// Un error de axios con la respuesta de M7.
function respuestaDeM7(status, data = {}, headers = {}) {
  return { response: { status, data, headers } };
}

test("sin respuesta de M7: error que se reintenta solo", () => {
  const error = explicarError({ code: "ERR_NETWORK" });

  expect(error.tipo).toBe("error");
  expect(error.titulo).toBe("No pudimos conectarnos con M7");
  expect(error.automatico).toBe(true);
  expect(error.reintentarEn).toBe(5);
});

test("M7 tardó demasiado", () => {
  expect(explicarError({ code: "ECONNABORTED" }).titulo).toBe("M7 tardó demasiado en responder");
});

test("un alta sin respuesta no se reintenta sola: puede haberse guardado", () => {
  const error = explicarError({ code: "ERR_NETWORK" }, { noRepetible: true });

  expect(error.automatico).toBe(false);
  expect(error.reintentar).toBe(true);
  expect(error.detalle).toMatch(/No sabemos si llegó a guardarse/);
});

test("sesión vencida en Keycloak o 401 de M7: volver a iniciar sesión", () => {
  expect(explicarError({ sesionVencida: true })).toMatchObject({ tipo: "sesion", iniciarSesion: true });
  expect(explicarError(respuestaDeM7(401))).toMatchObject({ tipo: "sesion", iniciarSesion: true });
});

test("403 y 404 explican qué pasó y no se reintentan", () => {
  const sinPermiso = explicarError(respuestaDeM7(403));
  const noEsta = explicarError(respuestaDeM7(404));

  expect(sinPermiso.titulo).toBe("No tenés permiso para hacer esto");
  expect(noEsta.titulo).toBe("No lo encontramos");
  expect(sinPermiso.reintentar).toBeFalsy();
  expect(noEsta.reintentar).toBeFalsy();
});

test("una regla de negocio de M7 (409 o 422) es un rechazo con el título de M7", () => {
  const error = explicarError(
    respuestaDeM7(409, { title: "El viaje ya tiene un pago que no fue rechazado", detail: "Detalle" })
  );

  expect(error).toMatchObject({
    tipo: "rechazo",
    titulo: "El viaje ya tiene un pago que no fue rechazado",
    detalle: "Detalle",
  });
});

test("un 400 pide revisar los datos y guarda el detalle técnico", () => {
  const error = explicarError(respuestaDeM7(400, { detail: "body.ultimos_4: formato inválido" }));

  expect(error.tipo).toBe("rechazo");
  expect(error.titulo).toBe("Hay datos para revisar");
  expect(error.tecnico).toBe("body.ultimos_4: formato inválido");
});

test("503 espera lo que dice Retry-After y se reintenta solo", () => {
  const error = explicarError(respuestaDeM7(503, {}, { "retry-after": "7" }));

  expect(error).toMatchObject({ tipo: "error", reintentar: true, automatico: true, reintentarEn: 7 });
});

test("un error de M7 muestra el X-Request-Id para soporte", () => {
  const error = explicarError(respuestaDeM7(500, {}, { "x-request-id": "abc-123" }));

  expect(error.titulo).toBe("Algo falló en M7");
  expect(error.codigo).toBe("abc-123");
});
