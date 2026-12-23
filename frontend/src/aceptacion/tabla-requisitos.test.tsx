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

// --- Revisión de EBI-154 --------------------------------------------------------------------------------------

/** «SINT Requisito NNN» de un texto del fixture largo. */
const numero = (texto: string | null | undefined) => /SINT Requisito \d{3}/.exec(texto ?? "")?.[0];
const TODAS_PENDIENTES = largas.elementos.map((r) => ({ ...r, estado_revision: "pendiente_revision" }));
const PENDIENTES = largas.elementos.filter((r) => r.estado_revision === "pendiente_revision");

/** Dónde está el foco, en una forma que se lea bien al fallar. */
function foco(): string {
  const elemento = document.activeElement;
  if (elemento?.matches('tr[data-fila="propuesta"]')) return `fila ${numero(elemento.textContent)}`;
  return `${elemento?.tagName} ${elemento?.textContent?.slice(0, 40)}`;
}
const ENCABEZADO = "H2 Propuestas de requisitos";

function retenida() {
  let soltar = () => {};
  const promesa = new Promise<void>((resolver) => {
    soltar = resolver;
  });
  return { promesa, soltar: () => soltar() };
}

const confirmarDe = (texto: string) => within(filaDe(texto)).getByRole("button", { name: "Confirmar" });

it("[tabla-requisitos-completa:mas-de-200-propuestas] si otra sesión confirma una entre dos páginas, no omite ni repite ninguna", async () => {
  const usuario = userEvent.setup();
  let cambiada = false;
  const api = abrirDetalle({
    licitacion: "larga",
    requisitos: TODAS_PENDIENTES,
    antesDeServirPagina: ({ estado, desplazamiento }) => {
      if (cambiada || estado !== "pendiente_revision" || desplazamiento === 0) return;
      cambiada = true;
      api.confirmarEnOtraSesion(TODAS_PENDIENTES[0].id);
    },
  });
  await esperarPropuestas(250);

  await usuario.selectOptions(selector(), "Pendiente de revisión");

  const quedan = TODAS_PENDIENTES.slice(1).map((r) => numero(r.texto_literal));
  await waitFor(
    () => {
      expect(cambiada).toBe(true);
      expect(filas().map((f) => numero(f.textContent))).toEqual(quedan);
      expect(recuento().textContent?.trim()).toBe("249 de 249");
    },
    { timeout: 10_000 },
  );
}, 30_000);

// El foco va a la fila, no a su botón «Confirmar»: una tecla mantenida no debe confirmar la siguiente.
it.each([
  { caso: "sin filtro, a la siguiente pendiente", filtro: null, confirmada: 1, destino: 2 },
  { caso: "filtrando las pendientes, a la siguiente pendiente", filtro: "Pendiente de revisión", confirmada: 1, destino: 2 },
  {
    caso: "sin filtro y siendo la última pendiente, a la pendiente anterior",
    filtro: null,
    confirmada: PENDIENTES.length - 1,
    destino: PENDIENTES.length - 2,
  },
  {
    caso: "filtrando las pendientes y siendo la última, a la pendiente anterior",
    filtro: "Pendiente de revisión",
    confirmada: PENDIENTES.length - 1,
    destino: PENDIENTES.length - 2,
  },
])(
  "[tabla-requisitos-completa:confirmar-uno-desde-la-tabla] lleva el foco $caso",
  async ({ filtro, confirmada, destino }) => {
    const usuario = userEvent.setup();
    abrirDetalle({ licitacion: "larga" });
    await esperarPropuestas(250);
    if (filtro) {
      await usuario.selectOptions(selector(), filtro);
      await esperarPropuestas(PENDIENTES.length);
    }

    await usuario.click(confirmarDe(PENDIENTES[confirmada].texto_literal));

    if (filtro) await esperarPropuestas(PENDIENTES.length - 1);
    else {
      await waitFor(() =>
        expect(within(filaDe(PENDIENTES[confirmada].texto_literal)).getByRole("cell", { name: "Confirmado" })).toBeTruthy(),
      );
    }
    await waitFor(() => expect(foco()).toBe(`fila ${numero(PENDIENTES[destino].texto_literal)}`));
  },
  60_000,
);

it("[tabla-requisitos-completa:confirmar-uno-desde-la-tabla] sin más pendientes, lleva el foco al encabezado", async () => {
  const usuario = userEvent.setup();
  const requisitos = largas.elementos.slice(0, 5).map((r, i) => ({
    ...r,
    estado_revision: i === 2 ? "pendiente_revision" : "validado_automaticamente",
  }));
  abrirDetalle({ licitacion: "larga", requisitos });
  await esperarPropuestas(5);

  await usuario.click(confirmarDe(requisitos[2].texto_literal));

  await waitFor(() => expect(within(filaDe(requisitos[2].texto_literal)).getByRole("cell", { name: "Confirmado" })).toBeTruthy());
  await waitFor(() => expect(foco()).toBe(ENCABEZADO));
});

it("[tabla-requisitos-completa:confirmar-uno-desde-la-tabla] varios clics con el PATCH en vuelo envían uno solo", async () => {
  const usuario = userEvent.setup();
  const enVuelo = retenida();
  const api = abrirDetalle({ licitacion: "procesada", antesDeDecidir: () => enVuelo.promesa });
  await waitFor(() => expect(filas()).toHaveLength(3));
  const patches = () => api.llamadas.filter((l) => l.metodo === "PATCH");

  await usuario.click(confirmarDe(VISITA));
  await usuario.click(confirmarDe(VISITA));
  await usuario.click(confirmarDe(VISITA));
  expect(patches()).toHaveLength(1);

  enVuelo.soltar();

  await waitFor(() => expect(within(filaDe(VISITA)).getByRole("cell", { name: "Confirmado" })).toBeTruthy());
  expect(patches()).toHaveLength(1);
});

it("[tabla-requisitos-completa:confirmar-uno-desde-la-tabla] si la API lo rechaza, avisa y la fila sigue pendiente", async () => {
  const usuario = userEvent.setup();
  const rechazo = () =>
    new Response(JSON.stringify({ title: "error", status: 500, detail: "SINT no se pudo guardar la decisión" }), {
      status: 500,
      headers: { "Content-Type": "application/problem+json" },
    });
  const api = abrirDetalle({ licitacion: "procesada", antesDeDecidir: rechazo });
  await waitFor(() => expect(filas()).toHaveLength(3));

  await usuario.click(confirmarDe(VISITA));

  expect((await screen.findByRole("alert")).textContent?.trim()).toBeTruthy();
  expect(api.llamadas.filter((l) => l.metodo === "PATCH")).toHaveLength(1);
  expect(within(filaDe(VISITA)).getByRole("cell", { name: "Pendiente de revisión" })).toBeTruthy();
  expect(confirmarDe(VISITA)).toBeTruthy();
});

it("[tabla-requisitos-completa:filtro-por-estado-de-revision] una respuesta vieja que llega tarde no pisa el filtro elegido", async () => {
  const usuario = userEvent.setup();
  const descartadas = largas.elementos.filter((r) => r.estado_revision === "descartado");
  const api = abrirDetalle({ licitacion: "larga", retenerPagina: 2 });
  await waitFor(() =>
    expect(api.a("GET", `${RUTA}/requisitos`).map((l) => l.consulta.get("desplazamiento"))).toContain("200"),
  );

  await usuario.selectOptions(selector(), "Descartado");
  await esperarPropuestas(descartadas.length);
  api.soltarPagina();
  // Deja que la carga abandonada reciba su última página.
  await new Promise((resolver) => setTimeout(resolver, 200));

  expect(recuento().textContent?.trim()).toBe(`${descartadas.length} de ${descartadas.length}`);
  expect(filas().map((f) => numero(f.textContent))).toEqual(descartadas.map((r) => numero(r.texto_literal)));
}, 30_000);

it("[tabla-requisitos-completa:recuento-mientras-carga] al cambiar de filtro no quedan filas ni recuento del anterior", async () => {
  const usuario = userEvent.setup();
  const respuesta = retenida();
  abrirDetalle({
    licitacion: "larga",
    antesDeServirPagina: ({ estado }) => (estado === "descartado" ? respuesta.promesa : undefined),
  });
  await esperarPropuestas(250);

  await usuario.selectOptions(selector(), "Descartado");

  expect(recuento().textContent?.trim()).toBe("Cargando propuestas…");
  expect(filas()).toHaveLength(0);
  expect(screen.queryByText(/^\d+ de \d+$/)).toBeNull();

  respuesta.soltar();

  await esperarPropuestas(largas.elementos.filter((r) => r.estado_revision === "descartado").length);
}, 30_000);
