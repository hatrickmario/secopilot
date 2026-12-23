// tabla-requisitos-completa · Requirements: Todas las propuestas en la tabla (FR-20, FR-30) y Confirmar una propuesta
// (FR-20). La API falsa pagina como la real: `limite` de 200 como máximo, `desplazamiento` y `total`.
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it } from "vitest";

import { LICITACION_ID, type Llamada, type OpcionesApi } from "./apiFalsa";
import largas from "./fixtures/requisitos-250.json";
import { abrir } from "./preparar";

const RUTA = `/api/v1/licitaciones/${LICITACION_ID}`;
const VISITA = "SINT El proponente debe asistir a la visita técnica del 10 de enero.";
const VISITA_ID = "33333333-3333-4333-8333-333333333333";
const ESTADOS = [
  ["validado_automaticamente", "Validado automáticamente"],
  ["pendiente_revision", "Pendiente de revisión"],
  ["confirmado", "Confirmado"],
  ["descartado", "Descartado"],
] as const;

const abrirDetalle = (opciones: OpcionesApi) =>
  abrir(`/licitaciones/${LICITACION_ID}`, { conSesion: true, ...opciones });

// La tabla y el recuento se buscan cada vez: la interfaz puede desmontarlos mientras carga.
const tabla = () => screen.getByRole("table", { name: "Propuestas de requisitos" });
const filas = () =>
  Array.from(screen.queryByRole("table", { name: "Propuestas de requisitos" })?.querySelectorAll<HTMLElement>(
    'tr[data-fila="propuesta"]',
  ) ?? []);
const recuento = () => screen.getByRole("status", { name: "Recuento de propuestas" });
const selector = () => screen.getByRole("combobox", { name: "Estado de revisión" });

function filaDe(texto: string): HTMLElement {
  const fila = filas().find((f) => f.textContent?.includes(texto));
  if (!fila) throw new Error(`sin fila con «${texto}»`);
  return fila;
}

/** Espera a que la tabla tenga `n` filas de propuesta y el recuento diga «n de n». */
async function esperarPropuestas(n: number) {
  await waitFor(
    () => {
      expect(filas()).toHaveLength(n);
      expect(recuento().textContent?.trim()).toBe(`${n} de ${n}`);
    },
    { timeout: 10_000 },
  );
}

/** Los `desplazamiento` pedidos de la lista sin filtro o de la de un estado; todas las páginas son de 200. */
function paginasPedidas(llamadas: Llamada[], estado: string | null): number[] {
  const pedidas = llamadas.filter((l) => l.consulta.get("estado_revision") === estado);
  for (const llamada of pedidas) expect(llamada.consulta.get("limite")).toBe("200");
  return [...new Set(pedidas.map((l) => Number(l.consulta.get("desplazamiento") ?? 0)))].sort((a, b) => a - b);
}

// Sin `describe`: Vitest antepone su nombre al del caso en el JUnit y el check trace busca `[<change>:<slug>]` al
// principio del nombre.
it("[tabla-requisitos-completa:mas-de-200-propuestas] muestra las 250 filas, en el orden de la API, y «250 de 250»", async () => {
  const api = abrirDetalle({ licitacion: "larga" });

  await esperarPropuestas(250);

  const mostradas = filas().map((f) => /SINT Requisito \d{3}:/.exec(f.textContent ?? "")?.[0]);
  expect(mostradas).toEqual(largas.elementos.map((r) => r.texto_literal.slice(0, "SINT Requisito 000:".length)));
  // El recuento va encima de la tabla.
  expect(recuento().compareDocumentPosition(tabla()) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(paginasPedidas(api.a("GET", `${RUTA}/requisitos`), null)).toEqual([0, 200]);
}, 30_000);

it("[tabla-requisitos-completa:filtro-por-estado-de-revision] el selector muestra las de cada estado con el total de la API", async () => {
  const usuario = userEvent.setup();
  const api = abrirDetalle({ licitacion: "larga" });
  await screen.findByRole("table", { name: "Propuestas de requisitos" });

  const opciones = within(selector()).getAllByRole("option");
  expect(opciones.map((o) => o.textContent)).toEqual(["Todos", ...ESTADOS.map(([, nombre]) => nombre)]);
  expect(screen.queryByRole("checkbox", { name: "Solo pendientes" })).toBeNull();

  for (const [estado, nombre] of ESTADOS) {
    const esperadas = largas.elementos.filter((r) => r.estado_revision === estado);
    await usuario.selectOptions(selector(), nombre);
    await esperarPropuestas(esperadas.length);
    for (const [i, fila] of filas().entries()) {
      expect(fila.textContent).toContain(esperadas[i].texto_literal);
      expect(within(fila).getByRole("cell", { name: nombre })).toBeTruthy();
    }
    expect(paginasPedidas(api.a("GET", `${RUTA}/requisitos`), estado)).toEqual([0]);
  }

  await usuario.selectOptions(selector(), "Todos");
  await esperarPropuestas(250);
}, 60_000);

it("[tabla-requisitos-completa:filtro-por-estado-de-revision] un estado con más de 200 propuestas las muestra todas", async () => {
  const usuario = userEvent.setup();
  const requisitos = largas.elementos.map((r, i) => ({
    ...r,
    estado_revision: i < 20 ? "pendiente_revision" : "validado_automaticamente",
  }));
  const api = abrirDetalle({ licitacion: "larga", requisitos });
  await screen.findByRole("table", { name: "Propuestas de requisitos" });

  await usuario.selectOptions(selector(), "Validado automáticamente");

  await esperarPropuestas(230);
  expect(paginasPedidas(api.a("GET", `${RUTA}/requisitos`), "validado_automaticamente")).toEqual([0, 200]);
}, 30_000);

it("[tabla-requisitos-completa:recuento-mientras-carga] sin la segunda página no pinta filas ni un recuento parcial", async () => {
  const api = abrirDetalle({ licitacion: "larga", retenerPagina: 2 });
  await waitFor(() =>
    expect(api.a("GET", `${RUTA}/requisitos`).map((l) => l.consulta.get("desplazamiento"))).toContain("200"),
  );

  // La primera página ya llegó; la segunda sigue retenida.
  expect(recuento().textContent?.trim()).toBe("Cargando propuestas…");
  expect(screen.getAllByText(/Cargando propuestas/)).toHaveLength(1);
  expect(filas()).toHaveLength(0);
  expect(screen.queryByText(/^\d+ de \d+$/)).toBeNull();

  api.soltarPagina();

  await esperarPropuestas(250);
  expect(screen.queryByText(/Cargando propuestas/)).toBeNull();
}, 30_000);

it("[tabla-requisitos-completa:confirmar-uno-desde-la-tabla] envía `accion` `confirmar` y la fila queda «Confirmado»", async () => {
  const usuario = userEvent.setup();
  const api = abrirDetalle({ licitacion: "procesada" });
  await waitFor(() => expect(filas()).toHaveLength(3));
  // Solo las pendientes ofrecen «Confirmar», junto a «Descartar».
  expect(within(filaDe("certificado de existencia")).queryByRole("button", { name: "Confirmar" })).toBeNull();
  expect(within(filaDe(VISITA)).getByRole("button", { name: "Descartar" })).toBeTruthy();

  await usuario.click(within(filaDe(VISITA)).getByRole("button", { name: "Confirmar" }));

  await waitFor(() => expect(within(filaDe(VISITA)).getByRole("cell", { name: "Confirmado" })).toBeTruthy());
  const cambios = api.llamadas.filter((l) => l.metodo === "PATCH");
  expect(cambios).toHaveLength(1);
  expect(cambios[0].ruta).toBe(`${RUTA}/requisitos/${VISITA_ID}`);
  expect(cambios[0].cuerpo).toEqual({ accion: "confirmar" });
  expect(cambios[0].cabeceras.get("X-Requested-With")).toBe("secopilot-web");
  expect(within(filaDe(VISITA)).queryByRole("button", { name: "Confirmar" })).toBeNull();
  // La otra pendiente no cambia.
  expect(within(filaDe("dos contratos")).getByRole("cell", { name: "Pendiente de revisión" })).toBeTruthy();
  expect(within(filaDe("dos contratos")).getByRole("button", { name: "Confirmar" })).toBeTruthy();
});

it("[tabla-requisitos-completa:confirmar-uno-desde-la-tabla] filtrando las pendientes, la confirmada sale y el recuento cambia", async () => {
  const usuario = userEvent.setup();
  const api = abrirDetalle({ licitacion: "procesada" });
  await waitFor(() => expect(filas()).toHaveLength(3));
  await usuario.selectOptions(selector(), "Pendiente de revisión");
  await esperarPropuestas(2);

  await usuario.click(within(filaDe(VISITA)).getByRole("button", { name: "Confirmar" }));

  await esperarPropuestas(1);
  expect(filas()[0].textContent).toContain("dos contratos");
  expect(api.llamadas.filter((l) => l.metodo === "PATCH").map((l) => l.cuerpo)).toEqual([{ accion: "confirmar" }]);
});
