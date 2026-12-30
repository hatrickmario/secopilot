// detalle-licitacion · Requirements: Documentos del borrador, Corregir la clasificación y la ficha, Avisos del borrador
// y Operar los documentos del borrador (FR-02, FR-05, FR-06, FR-28, FR-30). La API simulada responde como
// `backend/openapi.json` sobre `fixtures/detalle-borrador.json` y guarda lo que se opera: «tras recargar» es volver a
// montar la pantalla contra ella.
import { cleanup, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { crearApiFalsa, LICITACION_ID, type Operacion, type OpcionesApi } from "./apiFalsa";
import borrador from "./fixtures/detalle-borrador.json";
import { abrirCon } from "./preparar";

const RUTA = `/api/v1/licitaciones/${LICITACION_ID}`;
const PANTALLA = `/licitaciones/${LICITACION_ID}`;
const AVISO_IA = "El contenido que cargas se envía a servicios externos de IA. No cargues documentos confidenciales.";
const COLUMNAS = ["Nombre", "Rol", "Versión", "Categorías", "Vigencia", "Estado", "Calidad", "Acciones"] as const;
const ACCIONES = ["Corregir", "Reemplazar", "Retirar", "Reintentar", "Reextraer requisitos"];
type Columna = (typeof COLUMNAS)[number];

const NOMBRES = borrador.documentos.elementos.map((d) => d.nombre);
const [DEFINITIVO, PROYECTO, ZIP, DESDE_ZIP, DEFICIENTE, FALLIDO, ADENDA, SIN_CLASIFICAR] = NOMBRES;
const idDe = (nombre: string) => borrador.documentos.elementos.find((d) => d.nombre === nombre)!.id;
const trabajoDe = (nombre: string) => borrador.documentos.elementos.find((d) => d.nombre === nombre)!.trabajo_fallido_id;
const rutaDe = (nombre: string) => `${RUTA}/documentos/${idDe(nombre)}`;
const pdf = (nombre: string) => new File(["%PDF-1.7 SINT"], nombre, { type: "application/pdf" });

type Api = ReturnType<typeof crearApiFalsa>;

const nuevaApi = (opciones: OpcionesApi = {}) =>
  crearApiFalsa({ conSesion: true, licitacion: "sembrada", ...opciones });

const tabla = () => screen.getByRole("table", { name: "Documentos" });
const cabecera = () =>
  within(tabla())
    .getAllByRole("columnheader")
    .map((c) => c.textContent?.trim());

/** La fila de un documento: su nombre abre la primera celda (el ZIP no es el prefijo de la ruta de su hijo). */
function fila(nombre: string): HTMLTableRowElement {
  const encontrada = Array.from(tabla().querySelectorAll("tr")).find((tr) => {
    const primera = tr.cells[0]?.textContent?.trim() ?? "";
    return tr.cells.length > 1 && primera.startsWith(nombre) && !primera.slice(nombre.length).startsWith("/");
  });
  expect(encontrada, `fila de «${nombre}»`).toBeDefined();
  return encontrada!;
}

const celda = (nombre: string, columna: Columna) =>
  fila(nombre).cells[COLUMNAS.indexOf(columna)].textContent?.trim() ?? "";

function boton(contenedor: HTMLElement, nombre: string): HTMLElement {
  const encontrado = within(contenedor).queryByRole("button", { name: nombre });
  expect(encontrado, `botón «${nombre}»`).not.toBeNull();
  return encontrado!;
}

const sinBoton = (contenedor: HTMLElement, nombre: string) =>
  expect(within(contenedor).queryByRole("button", { name: nombre }), `botón «${nombre}»`).toBeNull();

/** Monta el detalle y espera a la tabla de documentos con las columnas del design. */
async function montar(api: Api, columnas: readonly string[] = COLUMNAS): Promise<Api> {
  abrirCon(PANTALLA, api);
  await screen.findByRole("table", { name: "Documentos" });
  await waitFor(() => expect(cabecera()).toEqual(columnas));
  return api;
}

function recargar(api: Api) {
  cleanup();
  return montar(api);
}

async function formularioDe(usuario: ReturnType<typeof userEvent.setup>, nombre: string) {
  await usuario.click(boton(fila(nombre), "Corregir"));
  return screen.getByRole("form", { name: "Corregir documento" });
}

/** Abre la confirmación del retiro de un documento. */
async function pedirRetiro(usuario: ReturnType<typeof userEvent.setup>, nombre: string) {
  await usuario.click(boton(fila(nombre), "Retirar"));
  return screen.getByRole("alertdialog");
}

/** Abre el reemplazo de un documento y elige el archivo, sin enviarlo. */
async function elegirReemplazo(usuario: ReturnType<typeof userEvent.setup>, nombre: string, nuevo: string) {
  await usuario.click(boton(fila(nombre), "Reemplazar"));
  await usuario.upload(screen.getByLabelText("Archivo de reemplazo"), pdf(nuevo));
  return boton(document.body, "Subir reemplazo");
}

async function fichaEnPantalla() {
  const lista = await screen.findByLabelText("Ficha");
  const dato = (termino: string): HTMLElement => {
    const dt = Array.from(lista.querySelectorAll("dt")).find((e) => e.textContent?.trim() === termino);
    expect(dt, `dato «${termino}» de la ficha`).toBeDefined();
    return dt!.nextElementSibling as HTMLElement;
  };
  return { lista, dato };
}

const tituloDe = (dd: HTMLElement) => dd.getAttribute("title") ?? dd.querySelector("[title]")?.getAttribute("title") ?? "";
const digitos = (texto: string | null) => (texto ?? "").replace(/\D/g, "");
const espacios = (texto: string | null) => (texto ?? "").replace(/\s+/g, " ");
/** El formato de fecha de la interfaz desde S1. */
const enBogota = (valor: string) =>
  espacios(new Date(valor).toLocaleString("es-CO", { dateStyle: "medium", timeStyle: "short", timeZone: "America/Bogota" }));

// Sin `describe` alrededor de los casos de un escenario: el check trace busca `[<change>:<slug>]` al principio del
// nombre, y Vitest antepondría el del grupo.
it("[detalle-licitacion:documentos-del-borrador-sembrado] una fila por documento con su clasificación y calidad", async () => {
  await montar(nuevaApi());

  await waitFor(() => expect(tabla().querySelectorAll("tbody tr")).toHaveLength(8));
  for (const nombre of NOMBRES) fila(nombre);
  expect(celda(DEFINITIVO, "Rol")).toContain("Pliego");
  expect(celda(DEFINITIVO, "Versión")).toBe("Definitivo");
  for (const categoria of ["Jurídica", "Financiera", "Experiencia"]) {
    expect(celda(DEFINITIVO, "Categorías")).toContain(categoria);
  }
  expect(celda(DEFINITIVO, "Categorías")).not.toContain("corregido");
  expect(celda(DEFINITIVO, "Vigencia")).toBe("Vigente");
  expect(celda(DEFINITIVO, "Estado")).toContain("Procesado");
  expect(celda(DEFINITIVO, "Calidad")).toMatch(/^99\s?%$/);
  expect(celda(PROYECTO, "Versión")).toBe("Proyecto");
  expect(celda(PROYECTO, "Vigencia")).toBe("Sustituido");
  // El hijo del ZIP lleva la ruta dentro del ZIP, y las categorías que corrigió el usuario.
  expect(fila(DESDE_ZIP).cells[0].textContent).toContain("SINT-anexos.zip/SINT-anexo-tecnico-1.pdf");
  expect(celda(DESDE_ZIP, "Rol")).toContain("Anexo técnico");
  expect(celda(DESDE_ZIP, "Categorías")).toContain("Técnica");
  expect(celda(DESDE_ZIP, "Categorías")).toContain("(corregido)");
  expect(celda(DESDE_ZIP, "Categorías")).not.toContain("Documental");
  expect(celda(ADENDA, "Rol")).toContain("Adenda");
  expect(celda(ADENDA, "Versión")).toBe("Única");

  expect(celda(DEFICIENTE, "Calidad")).toMatch(/36\s?%/);
  expect(celda(DEFICIENTE, "Calidad")).toContain("Lectura deficiente");
  for (const otro of NOMBRES.filter((n) => n !== DEFICIENTE)) {
    expect(celda(otro, "Calidad"), otro).not.toContain("Lectura deficiente");
  }
  expect(celda(FALLIDO, "Calidad")).toBe("—");
});

it("[detalle-licitacion:documentos-del-borrador-sembrado] el ZIP tiene fila sin clasificación ni «Corregir»", async () => {
  await montar(nuevaApi());

  expect(fila(ZIP).cells[0].textContent?.replace(ZIP, "")).toContain("ZIP");
  for (const columna of ["Rol", "Versión", "Categorías", "Vigencia", "Calidad"] as const) {
    expect(celda(ZIP, columna), columna).toMatch(/^—?$/);
  }
  sinBoton(fila(ZIP), "Corregir");
  boton(fila(DEFINITIVO), "Corregir");
});

it("[detalle-licitacion:documentos-del-borrador-sembrado] el estado dice qué páginas buscar a mano y el avance del OCR", async () => {
  const api = nuevaApi();
  api.cambiarDocumento(idDe(PROYECTO), { estado: "en_procesamiento", paginas_ocr: { hechas: 1, total: 4 } });
  await montar(api);

  expect(celda(PROYECTO, "Estado")).toContain("En procesamiento");
  expect(celda(PROYECTO, "Estado")).toContain("OCR 1 de 4 páginas");
  expect(celda(ADENDA, "Estado")).toContain("Busca a mano sus requisitos (páginas 2, 3)");
  // El OCR de la adenda ya terminó.
  expect(celda(ADENDA, "Estado")).not.toContain("OCR 2 de 2");
});

it("[detalle-licitacion:rechazados-del-zip] el rechazado aparece con su nombre, su ZIP y su causa", async () => {
  await montar(nuevaApi());

  const region = screen.getByRole("region", { name: "Rechazados" });
  const elementos = within(region).getAllByRole("listitem");
  expect(elementos).toHaveLength(1);
  expect(elementos[0].textContent).toContain("SINT-formato.doc");
  expect(elementos[0].textContent).toContain("SINT-anexos.zip");
  expect(elementos[0].textContent).toContain("formato no admitido");
});

it("[detalle-licitacion:rechazados-del-zip] las causas propias de un ZIP también tienen etiqueta", async () => {
  const causas = ["zip_ruta_insegura", "zip_limite_excedido", "zip_ilegible"];
  const api = nuevaApi();
  api.cambiarDocumento(idDe(ZIP), {
    rechazados: causas.map((causa, i) => ({ ruta_interna: `sub/SINT-${i}.pdf`, causa, existente_id: null })),
  });
  await montar(api);

  const elementos = within(screen.getByRole("region", { name: "Rechazados" })).getAllByRole("listitem");
  expect(elementos).toHaveLength(3);
  elementos.forEach((elemento, i) => {
    expect(elemento.textContent).toContain(`sub/SINT-${i}.pdf`);
    expect(elemento.textContent).not.toContain(causas[i]);
  });
});

it("[detalle-licitacion:lectura-fallida-con-reintento] muestra la causa y reintenta el trabajo fallido", async () => {
  const usuario = userEvent.setup();
  const api = await montar(nuevaApi());

  expect(celda(FALLIDO, "Estado")).toContain("Lectura fallida");
  expect(celda(FALLIDO, "Estado")).toContain("ilegible");
  sinBoton(fila(DEFINITIVO), "Reintentar");
  sinBoton(fila(FALLIDO), "Reextraer requisitos");

  await usuario.click(boton(fila(FALLIDO), "Reintentar"));

  await waitFor(() => expect(celda(FALLIDO, "Estado")).toContain("En cola"));
  const llamadas = api.llamadas.filter((l) => l.metodo === "POST");
  expect(llamadas.map((l) => l.ruta)).toEqual([`${RUTA}/trabajos/${trabajoDe(FALLIDO)}/reintentar`]);
  expect(llamadas[0].cabeceras.get("X-Requested-With")).toBe("secopilot-web");
  sinBoton(fila(FALLIDO), "Reintentar");
});

it("[detalle-licitacion:documento-sin-clasificar] indica que falta clasificarlo y deja fijar el rol a mano", async () => {
  const usuario = userEvent.setup();
  const api = await montar(nuevaApi());

  expect(fila(SIN_CLASIFICAR).textContent).toContain("Falta clasificar");
  expect(fila(DEFINITIVO).textContent).not.toContain("Falta clasificar");
  boton(fila(SIN_CLASIFICAR), "Reintentar");
  const formulario = await formularioDe(usuario, SIN_CLASIFICAR);
  await usuario.selectOptions(within(formulario).getByRole("combobox", { name: "Rol" }), "Adenda");
  await usuario.click(boton(formulario, "Guardar"));

  await waitFor(() => expect(celda(SIN_CLASIFICAR, "Rol")).toContain("Adenda"));
  expect(celda(SIN_CLASIFICAR, "Rol")).toContain("(corregido)");
  expect(fila(SIN_CLASIFICAR).textContent).not.toContain("Falta clasificar");
  const cambios = api.a("PATCH", rutaDe(SIN_CLASIFICAR));
  expect(cambios).toHaveLength(1);
  expect(cambios[0].cuerpo).toEqual({ rol: "adenda" });
});

it("[detalle-licitacion:documento-sin-clasificar] «Reintentar» pide reintentar su clasificación fallida", async () => {
  const usuario = userEvent.setup();
  const api = await montar(nuevaApi());

  await usuario.click(boton(fila(SIN_CLASIFICAR), "Reintentar"));

  await waitFor(() => expect(celda(SIN_CLASIFICAR, "Estado")).toContain("En cola"));
  expect(api.a("POST", `${RUTA}/trabajos/${trabajoDe(SIN_CLASIFICAR)}/reintentar`)).toHaveLength(1);
});

it("[detalle-licitacion:corregir-la-version-de-un-documento] «Única» sigue tras recargar, marcada como corregida", async () => {
  const usuario = userEvent.setup();
  const api = await montar(nuevaApi());
  expect(celda(PROYECTO, "Versión")).toBe("Proyecto");

  const formulario = await formularioDe(usuario, PROYECTO);
  // El formulario va en la fila siguiente a la del documento.
  expect(fila(PROYECTO).nextElementSibling?.contains(formulario)).toBe(true);
  await usuario.selectOptions(within(formulario).getByRole("combobox", { name: "Versión" }), "Única");
  await usuario.click(boton(formulario, "Guardar"));
  await waitFor(() => expect(celda(PROYECTO, "Versión")).toContain("Única"));

  await recargar(api);
  await waitFor(() => expect(celda(PROYECTO, "Versión")).toContain("Única"));
  expect(celda(PROYECTO, "Versión")).toContain("(corregido)");
  // Solo se corrige lo que se cambió.
  expect(celda(PROYECTO, "Rol")).not.toContain("(corregido)");
  expect(celda(PROYECTO, "Categorías")).not.toContain("(corregido)");
  const cambios = api.a("PATCH", rutaDe(PROYECTO));
  expect(cambios).toHaveLength(1);
  expect(cambios[0].cuerpo).toEqual({ version: "unica" });
});

it("[detalle-licitacion:corregir-la-version-de-un-documento] también rol, vigencia y la lista de categorías", async () => {
  const usuario = userEvent.setup();
  const api = await montar(nuevaApi());

  const formulario = await formularioDe(usuario, DEFINITIVO);
  await usuario.selectOptions(within(formulario).getByRole("combobox", { name: "Rol" }), "Anexo técnico");
  await usuario.selectOptions(within(formulario).getByRole("combobox", { name: "Vigencia" }), "Sustituido");
  const categorias = within(formulario).getByRole("group", { name: "Categorías" });
  const casilla = (nombre: string) => within(categorias).getByRole<HTMLInputElement>("checkbox", { name: nombre });
  expect(casilla("Jurídica").checked).toBe(true);
  expect(casilla("Documental").checked).toBe(false);
  await usuario.click(casilla("Jurídica"));
  await usuario.click(casilla("Documental"));
  await usuario.click(boton(formulario, "Guardar"));

  await waitFor(() => expect(celda(DEFINITIVO, "Vigencia")).toContain("Sustituido"));
  expect(celda(DEFINITIVO, "Vigencia")).toContain("(corregido)");
  expect(celda(DEFINITIVO, "Rol")).toContain("Anexo técnico");
  expect(celda(DEFINITIVO, "Categorías")).toContain("Documental");
  expect(celda(DEFINITIVO, "Categorías")).not.toContain("Jurídica");
  const cuerpo = api.a("PATCH", rutaDe(DEFINITIVO))[0].cuerpo as { categorias: string[] };
  expect({ ...cuerpo, categorias: [...cuerpo.categorias].sort() }).toEqual({
    rol: "anexo_tecnico",
    vigencia: "sustituido",
    categorias: ["documental", "experiencia", "financiera"],
  });
});

it("[detalle-licitacion:corregir-la-version-de-un-documento] «Usar el valor del sistema» envía null en ese campo", async () => {
  const usuario = userEvent.setup();
  const api = await montar(nuevaApi());

  const formulario = await formularioDe(usuario, DESDE_ZIP);
  // El botón de un campo es el único que comparte contenedor con él.
  let campo: HTMLElement = within(formulario).getByRole("group", { name: "Categorías" });
  while (campo !== formulario && !within(campo).queryByRole("button", { name: "Usar el valor del sistema" })) {
    campo = campo.parentElement!;
  }
  await usuario.click(boton(campo, "Usar el valor del sistema"));
  // Puede enviarse al pulsarlo o al guardar.
  if (api.a("PATCH", rutaDe(DESDE_ZIP)).length === 0) await usuario.click(boton(formulario, "Guardar"));

  await waitFor(() => expect(celda(DESDE_ZIP, "Categorías")).toContain("Documental"));
  expect(celda(DESDE_ZIP, "Categorías")).not.toContain("(corregido)");
  const cambios = api.a("PATCH", rutaDe(DESDE_ZIP));
  expect(cambios).toHaveLength(1);
  expect(cambios[0].cuerpo).toEqual({ categorias: null });
});

it("[detalle-licitacion:corregir-el-presupuesto] la cabecera muestra el nuevo, del usuario, tras recargar", async () => {
  const usuario = userEvent.setup();
  const api = await montar(nuevaApi());
  const antes = await fichaEnPantalla();
  expect(digitos(antes.dato("Presupuesto oficial").textContent)).toBe("160000000");
  expect(antes.dato("Presupuesto oficial").textContent).not.toContain("(corregido)");

  await usuario.click(boton(document.body, "Corregir ficha"));
  const formulario = screen.getByRole("form", { name: "Corregir ficha" });
  within(formulario).getByLabelText("Fecha de cierre");
  const campo = within(formulario).getByLabelText("Presupuesto oficial");
  await usuario.clear(campo);
  await usuario.type(campo, "200000000");
  await usuario.click(boton(formulario, "Guardar"));
  await waitFor(() => expect(digitos(antes.dato("Presupuesto oficial").textContent)).toContain("200000000"));

  await recargar(api);
  const { lista, dato } = await fichaEnPantalla();
  expect(Array.from(lista.querySelectorAll("dt")).map((dt) => dt.textContent?.trim())).toEqual([
    "Nombre",
    "Descripción",
    "Referencia",
    "Entidad",
    "Fase",
    "Fecha de cierre",
    "Presupuesto oficial",
  ]);
  const { ficha, fecha_cierre } = borrador.licitacion;
  expect(dato("Nombre").textContent).toBe(ficha.nombre);
  expect(dato("Descripción").textContent).toBe(ficha.descripcion);
  expect(dato("Referencia").textContent).toBe(ficha.referencia);
  expect(dato("Entidad").textContent).toBe(ficha.entidad);
  expect(dato("Fase").textContent).toBe(ficha.fase);
  expect(espacios(dato("Fecha de cierre").textContent)).toContain(enBogota(fecha_cierre.efectivo));
  expect(dato("Fecha de cierre").textContent).toContain("(corregido)");
  const presupuesto = dato("Presupuesto oficial");
  expect(digitos(presupuesto.textContent)).toContain("200000000");
  expect(presupuesto.textContent).toContain("(corregido)");
  expect(digitos(tituloDe(presupuesto))).toContain("160000000");
  const cambios = api.a("PATCH", RUTA);
  expect(cambios).toHaveLength(1);
  // La fecha, que no se tocó, no viaja: si no, pasaría a ser del usuario.
  expect(Object.keys(cambios[0].cuerpo as object)).toEqual(["presupuesto_oficial"]);
  expect(String((cambios[0].cuerpo as { presupuesto_oficial: unknown }).presupuesto_oficial)).toBe("200000000");
});

it("[detalle-licitacion:avisos-del-borrador-sembrado] muestra los tres avisos con el texto de la API", async () => {
  await montar(nuevaApi());

  const region = screen.getByRole("region", { name: "Avisos" });
  const elementos = within(within(region).getByRole("list")).getAllByRole("listitem");
  expect(elementos.map((e) => e.textContent?.trim())).toEqual(borrador.licitacion.avisos.map((a) => a.texto));
});

it("[detalle-licitacion:avisos-del-borrador-sembrado] un texto que la interfaz no conoce se muestra tal cual", async () => {
  const api = nuevaApi();
  const texto = "SINT texto de un aviso que solo conoce la API";
  api.cambiarLicitacion({ avisos: [{ codigo: "propuestas_de_documento_no_vigente", texto, detalle: null }] });
  await montar(api);

  const region = screen.getByRole("region", { name: "Avisos" });
  expect(within(region).getAllByRole("listitem").map((e) => e.textContent?.trim())).toEqual([texto]);
});

it("[detalle-licitacion:reemplazar-y-retirar] reemplaza un documento y retira otro tras confirmar", async () => {
  const usuario = userEvent.setup();
  const api = await montar(nuevaApi());

  const subir = await elegirReemplazo(usuario, ADENDA, "SINT-adenda-2.pdf");
  // Toda carga muestra el aviso de IA (openspec/specs/interfaz-administracion, «Aviso de IA»).
  expect(screen.getByText(AVISO_IA)).toBeTruthy();
  await usuario.click(subir);

  await waitFor(() => expect(celda("SINT-adenda-2.pdf", "Estado")).toContain("En cola"));
  await waitFor(() => expect(celda(ADENDA, "Estado")).toContain("Retirado"));
  expect(celda(ADENDA, "Estado")).not.toContain("Procesado");
  expect(within(fila(ADENDA)).getByRole("link", { name: "Reemplazado por SINT-adenda-2.pdf" })).toBeTruthy();
  const reemplazo = api.a("PUT", rutaDe(ADENDA));
  expect(reemplazo).toHaveLength(1);
  expect(((reemplazo[0].cuerpo as FormData).get("archivo") as File).name).toBe("SINT-adenda-2.pdf");

  const dialogo = await pedirRetiro(usuario, DEFICIENTE);
  expect(dialogo.textContent).toContain("¿Retirar este documento?");
  expect(api.a("DELETE", rutaDe(DEFICIENTE))).toHaveLength(0);
  await usuario.click(boton(dialogo, "Retirar documento"));

  await waitFor(() => expect(celda(DEFICIENTE, "Estado")).toContain("Retirado"));
  expect(celda(DEFICIENTE, "Estado")).not.toContain("Procesado");
  expect(within(fila(DEFICIENTE)).queryByRole("link", { name: /Reemplazado por/ })).toBeNull();
  expect(screen.queryByRole("alertdialog")).toBeNull();
  expect(api.a("DELETE", rutaDe(DEFICIENTE))).toHaveLength(1);
});

it("[detalle-licitacion:reemplazar-y-retirar] «Cancelar» no retira nada", async () => {
  const usuario = userEvent.setup();
  const api = await montar(nuevaApi());

  const dialogo = await pedirRetiro(usuario, DEFINITIVO);
  await usuario.click(boton(dialogo, "Cancelar"));

  expect(screen.queryByRole("alertdialog")).toBeNull();
  expect(celda(DEFINITIVO, "Estado")).toContain("Procesado");
  expect(api.llamadas.filter((l) => l.metodo === "DELETE")).toHaveLength(0);
});

it("[detalle-licitacion:reemplazar-y-retirar] «Retirado» manda sobre el estado de procesamiento", async () => {
  const usuario = userEvent.setup();
  await montar(nuevaApi());

  const dialogo = await pedirRetiro(usuario, FALLIDO);
  await usuario.click(boton(dialogo, "Retirar documento"));

  await waitFor(() => expect(celda(FALLIDO, "Estado")).toContain("Retirado"));
  expect(celda(FALLIDO, "Estado")).not.toContain("Lectura fallida");
  sinBoton(fila(FALLIDO), "Reintentar");
});

// Agregar ya funciona desde S1: pasa antes de implementar y protege el formulario en el borrador nuevo.
it("[detalle-licitacion:reemplazar-y-retirar] agregar un documento lo suma a los que ya están", async () => {
  const usuario = userEvent.setup();
  abrirCon(PANTALLA, nuevaApi());

  await usuario.click(await screen.findByRole("button", { name: "Adjuntar documentos" }));
  await usuario.upload(screen.getByLabelText("Documentos PDF"), pdf("SINT-nuevo.pdf"));
  await usuario.click(screen.getByRole("button", { name: "Subir" }));

  await waitFor(() => expect(fila("SINT-nuevo.pdf").textContent).toContain("En cola"));
  fila(DEFINITIVO);
});

it("[detalle-licitacion:reextraer-un-documento] pide la reextracción y el documento pasa a «En cola»", async () => {
  const usuario = userEvent.setup();
  const api = await montar(nuevaApi());

  sinBoton(fila(FALLIDO), "Reextraer requisitos");
  sinBoton(fila(SIN_CLASIFICAR), "Reextraer requisitos");
  await usuario.click(boton(fila(DEFINITIVO), "Reextraer requisitos"));

  await waitFor(() => expect(celda(DEFINITIVO, "Estado")).toContain("En cola"));
  expect(api.a("POST", `${rutaDe(DEFINITIVO)}/reextraer`)).toHaveLength(1);
  sinBoton(fila(DEFINITIVO), "Reextraer requisitos");
});

it("[detalle-licitacion:solo-lectura-en-una-publicada] no hay ningún control para operar", async () => {
  abrirCon(PANTALLA, nuevaApi({ publicada: true }));
  const documentos = await screen.findByRole("table", { name: "Documentos" });
  // La columna «Acciones» puede quedarse vacía o desaparecer.
  await waitFor(() => expect(cabecera().slice(0, 7)).toEqual(COLUMNAS.slice(0, 7)));
  await waitFor(() => expect(documentos.querySelectorAll("tbody tr")).toHaveLength(8));
  expect((await fichaEnPantalla()).dato("Entidad").textContent).toBe(borrador.licitacion.ficha.entidad);

  for (const accion of ["Adjuntar documentos", "Corregir ficha", ...ACCIONES]) sinBoton(document.body, accion);
  expect(document.querySelector('input[type="file"]')).toBeNull();
});

// --- Lo que la API ya devuelve: errores, publicar y dobles pulsaciones --------------------------------------------

type Usuario = ReturnType<typeof userEvent.setup>;

/** Cada operación, hasta dejar a la vista el botón que la envía. */
const PREPARAR: Record<Operacion, (usuario: Usuario) => Promise<HTMLElement>> = {
  async corregirFicha(usuario) {
    await usuario.click(boton(document.body, "Corregir ficha"));
    const formulario = screen.getByRole("form", { name: "Corregir ficha" });
    const campo = within(formulario).getByLabelText("Presupuesto oficial");
    await usuario.clear(campo);
    await usuario.type(campo, "200000000");
    return boton(formulario, "Guardar");
  },
  async corregirDocumento(usuario) {
    const formulario = await formularioDe(usuario, PROYECTO);
    await usuario.selectOptions(within(formulario).getByRole("combobox", { name: "Versión" }), "Única");
    return boton(formulario, "Guardar");
  },
  reemplazar: (usuario) => elegirReemplazo(usuario, ADENDA, "SINT-adenda-2.pdf"),
  retirar: async (usuario) => boton(await pedirRetiro(usuario, DEFICIENTE), "Retirar documento"),
  reintentar: async () => boton(fila(FALLIDO), "Reintentar"),
  reextraer: async () => boton(fila(DEFINITIVO), "Reextraer requisitos"),
};

/** La llamada de cada operación. */
const LLAMADA: Record<Operacion, [string, string]> = {
  corregirFicha: ["PATCH", RUTA],
  corregirDocumento: ["PATCH", rutaDe(PROYECTO)],
  reemplazar: ["PUT", rutaDe(ADENDA)],
  retirar: ["DELETE", rutaDe(DEFICIENTE)],
  reintentar: ["POST", `${RUTA}/trabajos/${trabajoDe(FALLIDO)}/reintentar`],
  reextraer: ["POST", `${rutaDe(DEFINITIVO)}/reextraer`],
};

describe("un error de la API se muestra como alerta", () => {
  it.each<[Operacion, number, string, object]>([
    ["corregirFicha", 409, "licitacion-publicada", {}],
    ["corregirDocumento", 409, "licitacion-publicada", {}],
    ["reemplazar", 409, "documento-duplicado", {}],
    ["reemplazar", 422, "archivo-rechazado", { causa: "firma_no_coincide" }],
    ["retirar", 409, "licitacion-publicada", {}],
    ["reintentar", 409, "trabajo-no-fallido", {}],
    ["reextraer", 409, "documento-en-proceso", {}],
  ])("%s: %i %s", async (operacion, status, codigo, extra) => {
    const usuario = userEvent.setup();
    const api = await montar(nuevaApi());
    const detalle = `SINT detalle de ${codigo}`;
    api.fallar(operacion, status, codigo, detalle, { ...extra });

    await usuario.click(await PREPARAR[operacion](usuario));

    await waitFor(() => expect(screen.queryAllByRole("alert").map((a) => a.textContent).join(" ")).toContain(detalle));
    expect(api.a(...LLAMADA[operacion])).toHaveLength(1);
  });
});

describe("una doble pulsación no repite la operación", () => {
  it.each<Operacion>(["corregirFicha", "corregirDocumento", "reemplazar", "retirar", "reintentar", "reextraer"])(
    "%s",
    async (operacion) => {
      const usuario = userEvent.setup();
      const api = await montar(nuevaApi());
      const enviar = await PREPARAR[operacion](usuario);
      const soltar = api.retener(operacion);

      await usuario.dblClick(enviar);

      expect(api.a(...LLAMADA[operacion])).toHaveLength(1);
      soltar();
    },
  );
});

it("publicar con un documento sin clasificar lo dice con un texto, no con el código", async () => {
  const usuario = userEvent.setup();
  abrirCon(PANTALLA, nuevaApi());

  await usuario.click(await screen.findByRole("button", { name: "Publicar" }));

  const alerta = await screen.findByRole("alert");
  expect(alerta.textContent).toContain("No se puede publicar");
  expect(alerta.textContent).toMatch(/clasific/i);
  expect(alerta.textContent).not.toContain("documentos_sin_clasificar");
});
