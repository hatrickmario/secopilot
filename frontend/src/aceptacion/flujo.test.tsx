// interfaz-administracion · Requirement: Flujo de administración (FR-01).
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";

import { CODIGO, LICITACION_ID } from "./apiFalsa";
import { abrir } from "./preparar";

const RUTA = `/api/v1/licitaciones/${LICITACION_ID}`;
const PDF = new File(["%PDF-1.7 SINT"], "SINT-pliego.pdf", { type: "application/pdf" });

function filaDe(tabla: HTMLElement, texto: string): HTMLElement {
  const fila = within(tabla)
    .getAllByRole("row")
    .find((f) => f.textContent?.includes(texto));
  if (!fila) throw new Error(`sin fila con «${texto}»`);
  return fila;
}

/** Solo las propuestas: la fila del formulario de descarte (`data-fila="formulario"`) no cuenta. */
function filasDeDatos(tabla: HTMLElement): HTMLElement[] {
  return within(tabla)
    .getAllByRole("row")
    .filter((f) => f.getAttribute("data-fila") === "propuesta");
}

// Sin `describe`: Vitest antepone su nombre al del caso en el JUnit y el check trace busca `[<change>:<slug>]` al
// principio del nombre.
it("[interfaz-administracion:crear-y-adjuntar] crea el borrador desde el código, adjunta el PDF y sigue el avance", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const usuario = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
  const api = abrir("/licitaciones/nueva", { conSesion: true, licitacion: "nueva" });

  await usuario.type(await screen.findByLabelText("Código del proceso"), CODIGO);
  await usuario.click(screen.getByRole("button", { name: "Buscar en SECOP II" }));
  const fichas = await screen.findByRole("radiogroup", { name: "Fichas del proceso" });
  expect(within(fichas).getAllByRole("radio")).toHaveLength(2);
  await usuario.click(within(fichas).getByRole("radio", { name: /SINT Entidad Pública B/ }));
  await usuario.click(screen.getByRole("button", { name: "Crear borrador" }));

  expect(await screen.findByRole("heading", { name: new RegExp(CODIGO) })).toBeTruthy();
  expect(window.location.pathname).toBe(`/licitaciones/${LICITACION_ID}`);
  const creacion = api.a("POST", "/api/v1/licitaciones");
  expect(creacion).toHaveLength(1);
  expect(creacion[0].cuerpo).toEqual({ codigo: CODIGO, url_proceso: "https://sint.invalid/proceso/SINT-PROC-001/b" });
  expect(creacion[0].cabeceras.get("X-Requested-With")).toBe("secopilot-web");

  await usuario.click(screen.getByRole("button", { name: "Adjuntar documentos" }));
  await usuario.upload(screen.getByLabelText("Documentos PDF"), PDF);
  await usuario.click(screen.getByRole("button", { name: "Subir" }));

  const documentos = await screen.findByRole("table", { name: "Documentos" });
  await waitFor(() => expect(filaDe(documentos, "SINT-pliego.pdf").textContent).toContain("En cola"));
  const subida = api.a("POST", `${RUTA}/documentos`);
  expect(subida).toHaveLength(1);
  expect((subida[0].cuerpo as FormData).getAll("archivos")).toHaveLength(1);

  const avance = screen.getByRole("region", { name: "Avance" });
  await waitFor(() => expect(within(avance).getByText(/Lectura/)).toBeTruthy());
  expect(avance.textContent).toContain("Lectura: 0 de 1 hechos, 1 en cola");

  await vi.advanceTimersByTimeAsync(2000);
  await waitFor(() => expect(filaDe(documentos, "SINT-pliego.pdf").textContent).toContain("En procesamiento"));
  await vi.advanceTimersByTimeAsync(2000);
  await waitFor(() => expect(within(avance).getByText(/Extracción/)).toBeTruthy());
  await vi.advanceTimersByTimeAsync(2000);
  await waitFor(() => expect(filaDe(documentos, "SINT-pliego.pdf").textContent).toContain("Procesado"));
  expect(within(avance).getByText(/Validación/)).toBeTruthy();
  expect(avance.textContent).toContain("Validación: 3 de 3 hechos");
  expect(avance.textContent).toContain("Procesamiento terminado");

  // Al terminar, la interfaz vuelve a leer los documentos y las propuestas sin recargar la página.
  const propuestas = await screen.findByRole("table", { name: "Propuestas de requisitos" });
  await waitFor(() => expect(filasDeDatos(propuestas)).toHaveLength(3));
  // La tabla ya no tiene columna «Páginas» (detalle-licitacion): la relectura se comprueba en la llamada.
  await waitFor(() => expect(api.a("GET", `${RUTA}/documentos`).length).toBeGreaterThan(1));

  const sondeos = api.a("GET", `${RUTA}/avance`).length;
  await vi.advanceTimersByTimeAsync(10_000);
  expect(api.a("GET", `${RUTA}/avance`).length).toBe(sondeos);
});

it("[interfaz-administracion:tabla-de-propuestas] muestra tipo, categoría, página y estado, y filtra las pendientes", async () => {
  const usuario = userEvent.setup();
  abrir(`/licitaciones/${LICITACION_ID}`, { conSesion: true, licitacion: "procesada" });

  const tabla = await screen.findByRole("table", { name: "Propuestas de requisitos" });
  await waitFor(() => expect(filasDeDatos(tabla)).toHaveLength(3));
  const cabecera = within(tabla)
    .getAllByRole("columnheader")
    .map((c) => c.textContent);
  expect(cabecera).toEqual(expect.arrayContaining(["Tipo", "Categoría", "Página", "Estado de revisión"]));

  const existencia = filaDe(tabla, "certificado de existencia");
  expect(existencia.textContent).toContain("Habilitante");
  expect(existencia.textContent).toContain("Jurídica");
  expect(existencia.textContent).toContain("Validado automáticamente");
  const visita = filaDe(tabla, "visita técnica");
  expect(visita.textContent).toContain("Documento obligatorio");
  expect(visita.textContent).toContain("Documental");
  expect(visita.textContent).toContain("Pendiente de revisión");
  expect(within(visita).getByRole("cell", { name: "3" })).toBeTruthy();

  // La tabla se vuelve a buscar tras cada filtro: la interfaz puede desmontarla mientras carga.
  const actual = () => screen.getByRole("table", { name: "Propuestas de requisitos" });
  const selector = () => screen.getByRole("combobox", { name: "Estado de revisión" });
  await usuario.selectOptions(selector(), "Pendiente de revisión");
  await waitFor(() => expect(filasDeDatos(actual())).toHaveLength(2));
  for (const fila of filasDeDatos(actual())) expect(fila.textContent).toContain("Pendiente de revisión");

  await usuario.selectOptions(selector(), "Todos");
  await waitFor(() => expect(filasDeDatos(actual())).toHaveLength(3));
});

it("[interfaz-administracion:resolver-y-publicar] descarta uno con motivo, confirma en bloque y publica", async () => {
  const usuario = userEvent.setup();
  const api = abrir(`/licitaciones/${LICITACION_ID}`, { conSesion: true, licitacion: "procesada" });

  const tabla = await screen.findByRole("table", { name: "Propuestas de requisitos" });
  await waitFor(() => expect(filasDeDatos(tabla)).toHaveLength(3));

  await usuario.click(within(filaDe(tabla, "visita técnica")).getByRole("button", { name: "Descartar" }));
  await usuario.type(screen.getByLabelText("Motivo del descarte"), "SINT no aplica a esta contratación");
  await usuario.click(screen.getByRole("button", { name: "Confirmar descarte" }));
  await waitFor(() => expect(filaDe(tabla, "visita técnica").textContent).toContain("Descartado"));
  const descarte = api.llamadas.filter((l) => l.metodo === "PATCH");
  expect(descarte).toHaveLength(1);
  expect(descarte[0].cuerpo).toEqual({ accion: "descartar", motivo: "SINT no aplica a esta contratación" });
  expect(descarte[0].cabeceras.get("X-Requested-With")).toBe("secopilot-web");

  await usuario.click(screen.getByRole("button", { name: "Confirmar pendientes" }));
  await waitFor(() => expect(filaDe(tabla, "dos contratos").textContent).toContain("Confirmado"));
  expect(api.a("POST", `${RUTA}/requisitos/confirmar-pendientes`)).toHaveLength(1);

  await usuario.click(screen.getByRole("button", { name: "Publicar" }));
  expect(await screen.findByText("Publicada")).toBeTruthy();
  expect(api.a("POST", `${RUTA}/publicar`)).toHaveLength(1);

  await waitFor(() => expect(screen.queryByRole("button", { name: "Publicar" })).toBeNull());
  expect(screen.queryByRole("button", { name: "Adjuntar documentos" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Confirmar pendientes" })).toBeNull();
  // Tras confirmar en bloque ya no quedan pendientes, así que «Descartar» tampoco estaría en el borrador; la columna
  // de acciones sí: publicada, desaparece.
  expect(within(tabla).queryByRole("columnheader", { name: "Acciones" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Descartar" })).toBeNull();
});

it("[interfaz-administracion:resolver-y-publicar] si la API no deja publicar, dice qué falta", async () => {
  const usuario = userEvent.setup();
  abrir(`/licitaciones/${LICITACION_ID}`, { conSesion: true, licitacion: "procesada" });

  await usuario.click(await screen.findByRole("button", { name: "Publicar" }));

  expect((await screen.findByRole("alert")).textContent).toContain("requisitos pendientes");
  expect(screen.getByText("Borrador")).toBeTruthy();
});
