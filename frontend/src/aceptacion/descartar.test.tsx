// formulario-descartar · Requirement: Descartar desde la fila de la propuesta (FR-09).
// jsdom no calcula el diseño: se comprueban la posición en el DOM y el foco (design.md, «Decisions»).
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it } from "vitest";

import { LICITACION_ID } from "./apiFalsa";
import { abrir } from "./preparar";

const RUTA = `/api/v1/licitaciones/${LICITACION_ID}`;
const EXPERIENCIA = "SINT El proponente debe acreditar experiencia en dos contratos de suministro.";
const VISITA = "SINT El proponente debe asistir a la visita técnica del 10 de enero.";
const ULTIMA = "SINT Requisito 250: el proponente debe aportar el soporte sintético número 250.";

async function tablaCon(licitacion: "procesada" | "larga", texto: string) {
  const api = abrir(`/licitaciones/${LICITACION_ID}`, { conSesion: true, licitacion });
  const tabla = await screen.findByRole("table", { name: "Propuestas de requisitos" });
  await within(tabla).findByText(texto);
  return { api, tabla };
}

/** La fila de la propuesta. Se busca antes de abrir el formulario, que repite el texto literal. */
function filaDe(tabla: HTMLElement, texto: string): HTMLTableRowElement {
  const celda = within(tabla)
    .getAllByText(texto)
    .find((e) => !e.closest("form"));
  const fila = celda?.closest("tr");
  if (!fila) throw new Error(`sin fila con «${texto}»`);
  return fila;
}

const botonDescartar = (fila: HTMLElement) => within(fila).getByRole("button", { name: "Descartar" });
const motivo = () => screen.getByLabelText("Motivo del descarte") as HTMLTextAreaElement;

/** El único formulario abierto está en la tabla, en una fila de una sola celda justo después de `fila`. */
function formularioBajo(tabla: HTMLElement, fila: HTMLTableRowElement): HTMLElement {
  const formularios = screen.getAllByRole("form", { name: "Descartar requisito" });
  expect(formularios).toHaveLength(1);
  const formulario = formularios[0];
  expect(tabla.contains(formulario), "el formulario está dentro de la tabla").toBe(true);
  const suya = formulario.closest("tr") as HTMLTableRowElement;
  expect(suya).toBe(fila.nextElementSibling);
  expect(suya.cells).toHaveLength(1);
  expect(suya.cells[0].colSpan).toBe(within(tabla).getAllByRole("columnheader").length);
  expect(suya.getAttribute("data-fila")).toBe("formulario");
  expect(fila.getAttribute("data-fila")).toBe("propuesta");
  return formulario;
}

// Sin `describe`: Vitest antepone su nombre al del caso en el JUnit y el check trace busca `[<change>:<slug>]` al
// principio del nombre.
it("[formulario-descartar:descartar-en-una-tabla-larga] el formulario se abre bajo la última pendiente, con el foco en el motivo", async () => {
  const usuario = userEvent.setup();
  const { tabla } = await tablaCon("larga", ULTIMA);
  const ultima = filaDe(tabla, ULTIMA);

  await usuario.click(botonDescartar(ultima));

  const formulario = formularioBajo(tabla, ultima);
  expect(within(formulario).getByText(ULTIMA)).toBeTruthy();
  expect(within(formulario).getByRole("button", { name: "Confirmar descarte" })).toBeTruthy();
  expect(within(formulario).getByRole("button", { name: "Cancelar" })).toBeTruthy();
  expect(motivo().maxLength).toBe(2000);
  expect(motivo().required).toBe(true);
  expect(document.activeElement).toBe(motivo());
  expect(tabla.querySelectorAll('tr[data-fila="propuesta"]')).toHaveLength(250);
}, 30_000);

it("[formulario-descartar:cambiar-de-propuesta] el formulario pasa a la fila de la segunda propuesta, sin el motivo anterior", async () => {
  const usuario = userEvent.setup();
  const { tabla } = await tablaCon("procesada", VISITA);
  const experiencia = filaDe(tabla, EXPERIENCIA);
  const visita = filaDe(tabla, VISITA);

  await usuario.click(botonDescartar(experiencia));
  formularioBajo(tabla, experiencia);
  await usuario.type(motivo(), "SINT motivo de la primera");
  await usuario.click(botonDescartar(visita));

  const formulario = formularioBajo(tabla, visita);
  expect(within(formulario).getByText(VISITA)).toBeTruthy();
  expect(within(formulario).queryByText(EXPERIENCIA)).toBeNull();
  expect(motivo().value).toBe("");
  expect(document.activeElement).toBe(motivo());
});

it("[formulario-descartar:cancelar-el-descarte] cierra el formulario y devuelve el foco al botón de la fila", async () => {
  const usuario = userEvent.setup();
  const { api, tabla } = await tablaCon("procesada", VISITA);
  const visita = filaDe(tabla, VISITA);

  await usuario.click(botonDescartar(visita));
  await usuario.click(screen.getByRole("button", { name: "Cancelar" }));

  expect(screen.queryByRole("form", { name: "Descartar requisito" })).toBeNull();
  expect(visita.textContent).toContain("Pendiente de revisión");
  expect(api.llamadas.filter((l) => l.metodo === "PATCH")).toHaveLength(0);
  await waitFor(() => expect(document.activeElement).toBe(botonDescartar(visita)));
});

it("[formulario-descartar:confirmar-el-descarte-desde-la-fila] envía el motivo, cierra y lleva el foco al encabezado", async () => {
  const usuario = userEvent.setup();
  const { api, tabla } = await tablaCon("procesada", VISITA);
  const visita = filaDe(tabla, VISITA);

  await usuario.click(botonDescartar(visita));
  formularioBajo(tabla, visita);
  await usuario.type(motivo(), "SINT no aplica a esta contratación");
  await usuario.click(screen.getByRole("button", { name: "Confirmar descarte" }));

  await waitFor(() => expect(filaDe(tabla, VISITA).textContent).toContain("Descartado"));
  const cambios = api.llamadas.filter((l) => l.metodo === "PATCH");
  expect(cambios).toHaveLength(1);
  expect(cambios[0].ruta).toBe(`${RUTA}/requisitos/33333333-3333-4333-8333-333333333333`);
  expect(cambios[0].cuerpo).toEqual({ accion: "descartar", motivo: "SINT no aplica a esta contratación" });
  expect(screen.queryByRole("form", { name: "Descartar requisito" })).toBeNull();
  expect(tabla.querySelector('tr[data-fila="formulario"]')).toBeNull();

  // El encabezado es el `<caption>` de la tabla o el título de la sección, con `tabIndex={-1}`.
  await waitFor(() => expect(document.activeElement?.tagName).toMatch(/^(CAPTION|H2)$/));
  const encabezado = document.activeElement as HTMLElement;
  expect(encabezado.textContent?.trim()).toBe("Propuestas de requisitos");
  expect(encabezado.getAttribute("tabindex")).toBe("-1");
});

// Regresiones de Gate 2: una recarga que deja la propuesta sin estado pendiente cierra el formulario para siempre.
const selectorEstado = () => screen.getByRole("combobox", { name: "Estado de revisión" });
const tablaActual = () => screen.getByRole("table", { name: "Propuestas de requisitos" });
const formularioAbierto = () => screen.queryByRole("form", { name: "Descartar requisito" });

async function abrirDescarteYConfirmarPendientes(usuario: ReturnType<typeof userEvent.setup>, tabla: HTMLElement) {
  await usuario.click(botonDescartar(filaDe(tabla, VISITA)));
  await usuario.type(motivo(), "SINT motivo que no llegó a enviarse");
  await usuario.click(screen.getByRole("button", { name: "Confirmar pendientes" }));
}

it("[formulario-descartar:confirmar-el-descarte-desde-la-fila] «Confirmar pendientes» con el formulario abierto lo cierra al recargar", async () => {
  const usuario = userEvent.setup();
  const { api, tabla } = await tablaCon("procesada", VISITA);

  await abrirDescarteYConfirmarPendientes(usuario, tabla);

  await waitFor(() => expect(filaDe(tabla, VISITA).textContent).toContain("Confirmado"));
  await waitFor(() => expect(formularioAbierto()).toBeNull());
  expect(tabla.querySelector('tr[data-fila="formulario"]')).toBeNull();
  expect(api.llamadas.filter((l) => l.metodo === "PATCH")).toHaveLength(0);
});

it("[formulario-descartar:confirmar-el-descarte-desde-la-fila] filtrando las pendientes, el formulario de una propuesta que sale de la lista no reaparece", async () => {
  const usuario = userEvent.setup();
  const { api } = await tablaCon("procesada", VISITA);
  await usuario.selectOptions(selectorEstado(), "Pendiente de revisión");
  await waitFor(() => expect(tablaActual().querySelectorAll('tr[data-fila="propuesta"]')).toHaveLength(2));

  await abrirDescarteYConfirmarPendientes(usuario, tablaActual());

  await waitFor(() => expect(screen.queryByText(VISITA)).toBeNull());
  expect(formularioAbierto()).toBeNull();

  await usuario.selectOptions(selectorEstado(), "Todos");

  const recargada = await screen.findByRole("table", { name: "Propuestas de requisitos" });
  await within(recargada).findAllByText(VISITA);
  expect(filaDe(recargada, VISITA).textContent).toContain("Confirmado");
  expect(formularioAbierto()).toBeNull();
  expect(screen.queryByLabelText("Motivo del descarte")).toBeNull();
  expect(document.activeElement).toBe(selectorEstado());
  expect(api.llamadas.filter((l) => l.metodo === "PATCH")).toHaveLength(0);
});

it("[formulario-descartar:cambiar-de-propuesta] tras cambiar, confirmar envía el id y el motivo de la segunda", async () => {
  const usuario = userEvent.setup();
  const { api, tabla } = await tablaCon("procesada", VISITA);
  const experiencia = filaDe(tabla, EXPERIENCIA);
  const visita = filaDe(tabla, VISITA);

  await usuario.click(botonDescartar(experiencia));
  await usuario.type(motivo(), "SINT motivo de la primera");
  await usuario.click(botonDescartar(visita));
  await usuario.type(motivo(), "SINT motivo de la segunda");
  await usuario.click(screen.getByRole("button", { name: "Confirmar descarte" }));

  await waitFor(() => expect(filaDe(tabla, VISITA).textContent).toContain("Descartado"));
  const cambios = api.llamadas.filter((l) => l.metodo === "PATCH");
  expect(cambios).toHaveLength(1);
  expect(cambios[0].ruta).toBe(`${RUTA}/requisitos/33333333-3333-4333-8333-333333333333`);
  expect(cambios[0].cuerpo).toEqual({ accion: "descartar", motivo: "SINT motivo de la segunda" });
  expect(filaDe(tabla, EXPERIENCIA).textContent).toContain("Pendiente de revisión");
});
