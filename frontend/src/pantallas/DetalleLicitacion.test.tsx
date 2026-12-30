import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";

import { Aplicacion } from "../Aplicacion";
import { crearApiFalsa, LICITACION_ID } from "../aceptacion/apiFalsa";

afterEach(() => {
  cleanup();
  window.history.replaceState(null, "", "/");
});

const base = `/api/v1/licitaciones/${LICITACION_ID}`;
const RECARGAS = [`${base}/documentos`, `${base}/avance`, `${base}/requisitos`];

test.each([
  ["cambios_concurrentes", 2],
  ["requisitos_pendientes", 1],
])("publicar rechazado por %s deja %i lectura(s) de cada lista", async (condicion, lecturas) => {
  const api = crearApiFalsa({ conSesion: true, licitacion: "procesada" });
  const gets: string[] = [];
  vi.stubGlobal("fetch", (entrada: RequestInfo | URL, init?: RequestInit) => {
    const ruta = new URL(String(entrada), window.location.origin).pathname;
    if ((init?.method ?? "GET") === "GET") gets.push(ruta);
    if (ruta !== `${base}/publicar`) return api.fetch(entrada, init);
    const problema = {
      type: "https://secopilot.local/problemas/publicacion-no-permitida",
      title: "SINT",
      status: 409,
      detail: "SINT no se puede publicar",
      condiciones_incumplidas: [condicion],
    };
    const cabeceras = { "Content-Type": "application/problem+json" };
    return Promise.resolve(new Response(JSON.stringify(problema), { status: 409, headers: cabeceras }));
  });
  window.history.pushState(null, "", `/licitaciones/${LICITACION_ID}`);
  render(<Aplicacion />);
  await screen.findByRole("table", { name: "Propuestas de requisitos" });

  await userEvent.click(screen.getByRole("button", { name: "Publicar" }));
  await screen.findByRole("alert");

  await waitFor(() => {
    for (const ruta of RECARGAS) expect(gets.filter((g) => g === ruta)).toHaveLength(lecturas);
  });
});

// --- Detalle sobre el borrador sembrado (detalle-licitacion) --------------------------------------------------------

const DEFINITIVO = "SINT-pliego-definitivo.pdf";

async function abrirSembrada(fetch?: typeof globalThis.fetch) {
  const api = crearApiFalsa({ conSesion: true, licitacion: "sembrada" });
  vi.stubGlobal("fetch", fetch ?? api.fetch);
  window.history.pushState(null, "", `/licitaciones/${LICITACION_ID}`);
  render(<Aplicacion />);
  await screen.findByRole("table", { name: "Documentos" });
  await screen.findByText(DEFINITIVO);
  return api;
}

const filaDe = (nombre: string) => screen.getByText(nombre, { selector: "td" }).closest("tr")!;
const en = (fila: HTMLElement, nombre: string) => within(fila).getByRole("button", { name: nombre });

test("cancelar y guardar devuelven el foco al botón que abrió el formulario", async () => {
  await abrirSembrada();
  const corregir = en(filaDe(DEFINITIVO), "Corregir");

  await userEvent.click(corregir);
  expect(document.activeElement).toBe(screen.getByRole("combobox", { name: "Rol" }));
  await userEvent.click(screen.getByRole("button", { name: "Cancelar" }));
  expect(document.activeElement).toBe(corregir);

  await userEvent.click(corregir);
  await userEvent.selectOptions(screen.getByRole("combobox", { name: "Rol" }), "Otro");
  await userEvent.click(screen.getByRole("button", { name: "Guardar" }));
  await waitFor(() => expect(screen.queryByRole("form", { name: "Corregir documento" })).toBeNull());
  expect(document.activeElement).toBe(corregir);

  const ficha = screen.getByRole("button", { name: "Corregir ficha" });
  await userEvent.click(ficha);
  await userEvent.click(screen.getByRole("button", { name: "Cancelar" }));
  expect(document.activeElement).toBe(screen.getByRole("button", { name: "Corregir ficha" }));
});

test("el retiro se cancela con Escape y, al confirmarlo, el foco va a la fila", async () => {
  await abrirSembrada();

  await userEvent.click(en(filaDe(DEFINITIVO), "Retirar"));
  expect(document.activeElement?.textContent).toBe("Cancelar");
  await userEvent.keyboard("{Escape}");
  expect(screen.queryByRole("alertdialog")).toBeNull();
  expect(document.activeElement).toBe(en(filaDe(DEFINITIVO), "Retirar"));

  await userEvent.keyboard("{Enter}");
  await userEvent.click(screen.getByRole("button", { name: "Retirar documento" }));
  await waitFor(() => expect(within(filaDe(DEFINITIVO)).queryByRole("button")).toBeNull());
  expect(document.activeElement).toBe(filaDe(DEFINITIVO));
});

test("un error deja el formulario abierto con lo escrito", async () => {
  const api = await abrirSembrada();
  api.fallar("corregirDocumento", 422, "validacion", "SINT valor no válido");

  await userEvent.click(en(filaDe(DEFINITIVO), "Corregir"));
  await userEvent.selectOptions(screen.getByRole("combobox", { name: "Rol" }), "Otro");
  await userEvent.click(screen.getByRole("button", { name: "Guardar" }));

  expect((await screen.findByRole("alert")).textContent).toBe("SINT valor no válido");
  expect(screen.getByRole<HTMLSelectElement>("combobox", { name: "Rol" }).value).toBe("otro");
});

test("la fecha se envía con la zona de Bogotá y el presupuesto, como cadena exacta", async () => {
  const api = await abrirSembrada();
  await userEvent.click(screen.getByRole("button", { name: "Corregir ficha" }));
  const fecha = screen.getByLabelText<HTMLInputElement>("Fecha de cierre");
  expect(fecha.value).toBe("2027-02-03T17:00");
  fireEvent.change(fecha, { target: { value: "2027-03-01T09:30" } });
  const presupuesto = screen.getByLabelText("Presupuesto oficial");

  await userEvent.clear(presupuesto);
  await userEvent.type(presupuesto, "200.000.000");
  await userEvent.click(screen.getByRole("button", { name: "Guardar" }));
  expect((await screen.findByRole("alert")).textContent).toContain("separadores de miles");
  expect(api.a("PATCH", base)).toHaveLength(0);

  await userEvent.clear(presupuesto);
  await userEvent.type(presupuesto, "9007199254740993.25");
  await userEvent.click(screen.getByRole("button", { name: "Guardar" }));
  await waitFor(() => expect(api.a("PATCH", base)).toHaveLength(1));
  expect(api.a("PATCH", base)[0].cuerpo).toEqual({
    fecha_cierre: "2027-03-01T09:30:00-05:00",
    presupuesto_oficial: "9007199254740993.25",
  });
});

test("una lectura anterior que llega tarde no pisa la posterior a la operación", async () => {
  const api = crearApiFalsa({ conSesion: true, licitacion: "sembrada" });
  let retener = false;
  let soltar = () => {};
  vi.stubGlobal("fetch", async (entrada: RequestInfo | URL, init?: RequestInit) => {
    const ruta = new URL(String(entrada), window.location.origin).pathname;
    const respuesta = await api.fetch(entrada, init);
    if (!retener || ruta !== `${base}/documentos` || (init?.method ?? "GET") !== "GET") return respuesta;
    // La respuesta se arma ya y se entrega cuando la prueba quiera.
    retener = false;
    const copia = new Response(await respuesta.text(), respuesta);
    await new Promise<void>((resolver) => (soltar = resolver));
    return copia;
  });
  window.history.pushState(null, "", `/licitaciones/${LICITACION_ID}`);
  render(<Aplicacion />);
  await screen.findByText(DEFINITIVO, { selector: "td" });

  retener = true;
  await userEvent.click(en(filaDe(DEFINITIVO), "Reextraer requisitos")); // su relectura queda retenida
  await waitFor(() => expect(filaDe(DEFINITIVO).textContent).toContain("En cola"));
  await userEvent.click(en(filaDe(DEFINITIVO), "Retirar"));
  await userEvent.click(screen.getByRole("button", { name: "Retirar documento" }));
  await waitFor(() => expect(filaDe(DEFINITIVO).textContent).toContain("Retirado"));

  await act(async () => soltar());

  expect(filaDe(DEFINITIVO).textContent).toContain("Retirado");
});

test("tras guardar la ficha el foco vuelve al botón «Corregir ficha»", async () => {
  await abrirSembrada();
  await userEvent.click(screen.getByRole("button", { name: "Corregir ficha" }));
  await userEvent.clear(screen.getByLabelText("Presupuesto oficial"));
  await userEvent.type(screen.getByLabelText("Presupuesto oficial"), "1234567.50");
  await userEvent.click(screen.getByRole("button", { name: "Guardar" }));

  await waitFor(() => expect(screen.queryByRole("form", { name: "Corregir ficha" })).toBeNull());
  await waitFor(() => expect(document.activeElement?.textContent).toBe("Corregir ficha"));
  expect(screen.getByLabelText("Ficha").textContent).toContain("1.234.567,50 (corregido)");
});

test.each([
  ["corregirFicha", "Corregir ficha"],
  ["corregirDocumento", "Corregir documento"],
] as const)("%s: la respuesta lenta no cierra un formulario vuelto a abrir", async (operacion, formulario) => {
  const api = await abrirSembrada();
  const soltar = api.retener(operacion);
  const boton = () =>
    operacion === "corregirFicha"
      ? screen.getByRole("button", { name: "Corregir ficha" })
      : en(filaDe(DEFINITIVO), "Corregir");

  await userEvent.click(boton());
  if (operacion === "corregirFicha") await userEvent.clear(screen.getByLabelText("Presupuesto oficial"));
  if (operacion === "corregirFicha") await userEvent.type(screen.getByLabelText("Presupuesto oficial"), "5");
  else await userEvent.selectOptions(screen.getByRole("combobox", { name: "Rol" }), "Otro");
  await userEvent.click(screen.getByRole("button", { name: "Guardar" }));
  await userEvent.click(screen.getByRole("button", { name: "Cancelar" }));
  await userEvent.click(boton());
  await act(async () => soltar());

  await waitFor(() => expect(api.a("GET", `${base}/documentos`).length).toBeGreaterThan(1));
  expect(screen.getByRole("form", { name: formulario })).toBeTruthy();
});

test("un rechazo del reemplazo dice la causa y sin motor de OCR se avisa de las páginas sin leer", async () => {
  const api = crearApiFalsa({ conSesion: true, licitacion: "sembrada" });
  const definitivo = "50555555-5555-4555-8555-555555555555";
  api.cambiarDocumento(definitivo, { paginas_requieren_ocr: [1, 2], paginas_ocr: null });
  api.fallar("reemplazar", 422, "archivo-rechazado", "El archivo no se admite.", { causa: "firma_no_coincide" });
  vi.stubGlobal("fetch", api.fetch);
  window.history.pushState(null, "", `/licitaciones/${LICITACION_ID}`);
  render(<Aplicacion />);
  await screen.findByText(DEFINITIVO, { selector: "td" });
  expect(filaDe(DEFINITIVO).textContent).toContain("Páginas sin leer: 1, 2");

  await userEvent.click(en(filaDe(DEFINITIVO), "Reemplazar"));
  await userEvent.upload(screen.getByLabelText("Archivo de reemplazo"), new File(["x"], "SINT-x.pdf"), {
    applyAccept: false,
  });
  await userEvent.click(screen.getByRole("button", { name: "Subir reemplazo" }));

  expect((await screen.findByRole("alert")).textContent).toContain("no corresponde a su formato");
});

test("el error de un sondeo desaparece con el siguiente que sale bien", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const api = crearApiFalsa({ conSesion: true, licitacion: "sembrada" });
  api.cambiarDocumento("50555555-5555-4555-8555-555555555555", { estado: "en_cola" });
  let avances = 0;
  vi.stubGlobal("fetch", (entrada: RequestInfo | URL, init?: RequestInit) => {
    const ruta = new URL(String(entrada), window.location.origin).pathname;
    if (ruta === `${base}/avance` && ++avances === 2) return Promise.resolve(new Response(null, { status: 500 }));
    return api.fetch(entrada, init);
  });
  window.history.pushState(null, "", `/licitaciones/${LICITACION_ID}`);
  render(<Aplicacion />);
  await screen.findByText(DEFINITIVO, { selector: "td" });

  await act(() => vi.advanceTimersByTimeAsync(2000));
  expect((await screen.findByRole("alert")).textContent).toBe("No se pudo leer el avance.");
  await act(() => vi.advanceTimersByTimeAsync(2000));

  await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
  vi.useRealTimers();
});
