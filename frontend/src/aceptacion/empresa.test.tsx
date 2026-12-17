// interfaz-empresa · Requirements: Flujo de empresa (FR-01, FR-33) y Aviso de IA para la empresa.
// Sin `describe`: Vitest antepone su nombre al del caso en el JUnit y el check trace busca `[<change>:<slug>]` al
// principio del nombre.
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";

import { LICITACION_ID } from "./apiFalsa";
import { crearApiEmpresa, POSTULACION_ID, REQUISITOS } from "./apiFalsaEmpresa";
import { abrirCon } from "./preparar";

const RUTA = `/api/v1/postulaciones/${POSTULACION_ID}`;
const AVISO = "El contenido que cargas se envía a servicios externos de IA. No cargues documentos confidenciales.";
const pdf = (nombre: string) => new File(["%PDF-1.7 SINT"], nombre, { type: "application/pdf" });

function filaDe(tabla: HTMLElement, texto: string): HTMLElement {
  const fila = within(tabla)
    .getAllByRole("row")
    .find((f) => f.textContent?.includes(texto));
  if (!fila) throw new Error(`sin fila con «${texto}»`);
  return fila;
}

function filasDeDatos(tabla: HTMLElement): HTMLElement[] {
  return within(tabla)
    .getAllByRole("row")
    .filter((f) => within(f).queryAllByRole("cell").length > 0);
}

/** Deja pasar ciclos de sondeo de 2 s (como mucho 10) hasta que se cumple la condición. */
async function sondearHasta(condicion: () => boolean): Promise<void> {
  for (let i = 0; i < 10 && !condicion(); i++) await vi.advanceTimersByTimeAsync(2000);
  expect(condicion()).toBe(true);
}

it("[interfaz-empresa:aplicar-desde-el-catalogo] aplica a una licitación publicada y ve su postulación", async () => {
  const usuario = userEvent.setup();
  const api = abrirCon("/catalogo", crearApiEmpresa({ conSesion: true, postulacion: "ninguna" }));

  const catalogo = await screen.findByRole("table", { name: "Licitaciones publicadas" });
  await usuario.click(within(filaDe(catalogo, "SINT-PROC-001")).getByRole("button", { name: "Aplicar" }));

  const requisitos = await screen.findByRole("table", { name: "Requisitos de la postulación" });
  expect(window.location.pathname).toBe(`/postulaciones/${POSTULACION_ID}`);
  expect(filasDeDatos(requisitos)).toHaveLength(3);
  expect(filaDe(requisitos, "certificado de existencia").textContent).toContain("Habilitante");
  expect(filaDe(requisitos, "visita técnica").textContent).toContain("Documento obligatorio");
  const alta = api.a("POST", "/api/v1/postulaciones");
  expect(alta).toHaveLength(1);
  expect(alta[0].cuerpo).toEqual({ licitacion_id: LICITACION_ID });
  expect(alta[0].cabeceras.get("X-Requested-With")).toBe("secopilot-web");
});

it("[interfaz-empresa:aplicar-desde-el-catalogo] una empresa que abre una ruta de administración vuelve al catálogo", async () => {
  abrirCon("/licitaciones/nueva", crearApiEmpresa({ conSesion: true, postulacion: "ninguna" }));

  expect(await screen.findByRole("table", { name: "Licitaciones publicadas" })).toBeTruthy();
  expect(window.location.pathname).toBe("/catalogo");
  expect(screen.queryByLabelText("Código del proceso")).toBeNull();
});

it("[interfaz-empresa:cargar-evidencias-y-confirmar] carga dos documentos, confirma y sigue el avance del análisis", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const usuario = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
  const api = abrirCon(`/postulaciones/${POSTULACION_ID}`, crearApiEmpresa({ conSesion: true, postulacion: "borrador" }));

  const requisitos = await screen.findByRole("table", { name: "Requisitos de la postulación" });
  const cargas: [string, string][] = [
    ["certificado de existencia", "SINT-A-existencia.pdf"],
    ["dos contratos", "SINT-A-experiencia.pdf"],
  ];
  for (const [requisito, archivo] of cargas) {
    await usuario.click(within(filaDe(requisitos, requisito)).getByRole("button", { name: "Cargar documentos" }));
    await usuario.upload(screen.getByLabelText("Documentos PDF"), pdf(archivo));
    await usuario.click(screen.getByRole("button", { name: "Subir" }));
    await waitFor(() => expect(filaDe(requisitos, requisito).textContent).toContain(archivo));
  }
  expect(api.a("POST", `${RUTA}/requisitos/${REQUISITOS[0]}/evidencias`)).toHaveLength(1);
  expect(api.a("POST", `${RUTA}/requisitos/${REQUISITOS[1]}/evidencias`)).toHaveLength(1);

  const confirmar = screen.getByRole("button", { name: "Confirmar e iniciar análisis" }) as HTMLButtonElement;
  expect(confirmar.disabled).toBe(true);
  await sondearHasta(() => !confirmar.disabled);
  expect(filaDe(requisitos, "dos contratos").textContent).toContain("Procesado");

  await usuario.click(confirmar);
  await waitFor(() => expect(window.location.pathname).toBe(`/postulaciones/${POSTULACION_ID}/resultado`));
  expect(api.a("POST", `${RUTA}/confirmar`)).toHaveLength(1);

  const avance = await screen.findByRole("region", { name: "Avance" });
  await waitFor(() => expect(within(avance).getByText(/Valoración/)).toBeTruthy());
  await sondearHasta(() => !!screen.queryByRole("table", { name: "Resultado por requisito" })?.textContent?.includes("Cumple"));

  const sondeos = api.a("GET", `${RUTA}/avance`).length;
  await vi.advanceTimersByTimeAsync(10_000);
  expect(api.a("GET", `${RUTA}/avance`).length).toBe(sondeos);
});

it("[interfaz-empresa:resultado-citado] cada requisito valorado trae estado, explicación y página citada", async () => {
  abrirCon(`/postulaciones/${POSTULACION_ID}/resultado`, crearApiEmpresa({ conSesion: true, postulacion: "analizada" }));

  const tabla = await screen.findByRole("table", { name: "Resultado por requisito" });
  await waitFor(() => expect(filasDeDatos(tabla)).toHaveLength(3));
  const cabecera = within(tabla)
    .getAllByRole("columnheader")
    .map((c) => c.textContent);
  expect(cabecera).toEqual(expect.arrayContaining(["Estado", "Explicación", "Página citada"]));

  const existencia = filaDe(tabla, "certificado de existencia");
  expect(existencia.textContent).toContain("Cumple");
  expect(existencia.textContent).toContain("El certificado acredita la existencia");
  expect(within(existencia).getByRole("cell", { name: "Página 1" })).toBeTruthy();
  const experiencia = filaDe(tabla, "dos contratos");
  expect(experiencia.textContent).toContain("Incierto");
  expect(experiencia.textContent).toContain("no consta que esté terminado");
  expect(within(experiencia).getByRole("cell", { name: "Página 3" })).toBeTruthy();
  const visita = filaDe(tabla, "visita técnica");
  expect(visita.textContent).toContain("Sin evidencia");
  expect(within(visita).queryByRole("cell", { name: /^Página/ })).toBeNull();
});

it("[interfaz-empresa:aplicar-desde-el-catalogo] con la postulación ya abierta, el catálogo lleva a ella", async () => {
  const usuario = userEvent.setup();
  const api = abrirCon("/catalogo", crearApiEmpresa({ conSesion: true, postulacion: "borrador" }));

  const catalogo = await screen.findByRole("table", { name: "Licitaciones publicadas" });
  const fila = filaDe(catalogo, "SINT-PROC-001");
  expect(within(fila).queryByRole("button", { name: "Aplicar" })).toBeNull();
  await usuario.click(within(fila).getByRole("link", { name: "Ver postulación" }));

  expect(await screen.findByRole("table", { name: "Requisitos de la postulación" })).toBeTruthy();
  expect(window.location.pathname).toBe(`/postulaciones/${POSTULACION_ID}`);
  expect(api.a("POST", "/api/v1/postulaciones")).toHaveLength(0);
});

it("[interfaz-empresa:resultado-citado] un requisito cuya valoración falló se muestra con su causa", async () => {
  abrirCon(
    `/postulaciones/${POSTULACION_ID}/resultado`,
    crearApiEmpresa({ conSesion: true, postulacion: "analizada", conFallo: true }),
  );

  const tabla = await screen.findByRole("table", { name: "Resultado por requisito" });
  await waitFor(() => expect(filasDeDatos(tabla)).toHaveLength(3));
  const experiencia = filaDe(tabla, "dos contratos");
  expect(experiencia.textContent).toContain("No analizado");
  expect(experiencia.textContent).toContain("modelo:grabacion_faltante");
  expect(within(experiencia).queryByRole("cell", { name: /^Página/ })).toBeNull();
});

it("[interfaz-empresa:aviso-al-cargar-evidencias] el formulario de carga de la postulación muestra el aviso de IA", async () => {
  const usuario = userEvent.setup();
  abrirCon(`/postulaciones/${POSTULACION_ID}`, crearApiEmpresa({ conSesion: true, postulacion: "borrador" }));

  const requisitos = await screen.findByRole("table", { name: "Requisitos de la postulación" });
  await usuario.click(within(filaDe(requisitos, "visita técnica")).getByRole("button", { name: "Cargar documentos" }));

  const formulario = screen.getByRole("form", { name: "Cargar documentos" });
  expect(formulario.textContent).toContain(AVISO);
  expect(screen.getByLabelText("Documentos PDF")).toBeTruthy();
});
