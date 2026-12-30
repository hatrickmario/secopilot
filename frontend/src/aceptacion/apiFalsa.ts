// API simulada para las pruebas de aceptación de la interfaz (design.md de interfaz-administracion, respuesta 4).
// Responde como `backend/openapi.json` a partir de las respuestas fijas de `fixtures/` y guarda cada llamada para que
// las pruebas comprueben qué envió la interfaz. Sustituye a `fetch` con `vi.stubGlobal`; no hay MSW.
import avances from "./fixtures/avances.json";
import cuentaAdministracion from "./fixtures/cuenta-administracion.json";
import borrador from "./fixtures/detalle-borrador.json";
import documentoFijo from "./fixtures/documento.json";
import fichas from "./fixtures/fichas.json";
import licitacionFija from "./fixtures/licitacion.json";
import licitacionesFijas from "./fixtures/licitaciones.json";
import requisitosLargos from "./fixtures/requisitos-250.json";
import requisitosFijos from "./fixtures/requisitos.json";

export const CLAVE_ADMIN = "SINT-clave-admin";
export const LICITACION_ID = licitacionFija.id;
export const CODIGO = licitacionFija.codigo;

/** Las seis operaciones del detalle (detalle-licitacion, design.md «Public interface»). */
export type Operacion =
  | "corregirFicha"
  | "corregirDocumento"
  | "reemplazar"
  | "retirar"
  | "reintentar"
  | "reextraer";

type Json = Record<string, unknown>;

export interface Llamada {
  metodo: string;
  ruta: string;
  consulta: URLSearchParams;
  cabeceras: Headers;
  cuerpo: unknown;
}

export interface OpcionesApi {
  /** Sesión de administración abierta al empezar. */
  conSesion?: boolean;
  /** `nueva`: no hay licitación; `procesada`: borrador con el pliego procesado y sus propuestas;
   *  `larga`: como `procesada`, con 250 propuestas (formulario-descartar); `sembrada`: el borrador de
   *  `fixtures/detalle-borrador.json`, con sus ocho documentos y avisos (detalle-licitacion). */
  licitacion?: "nueva" | "procesada" | "larga" | "sembrada";
  /** Con `sembrada`: la licitación ya está publicada. */
  publicada?: boolean;
  /** Con `larga` o `procesada`: propuestas que sustituyen a las del fixture. */
  requisitos?: object[];
  /** Número (desde 1) de la página de propuestas que no llega hasta que la prueba llama a `soltarPagina()`. */
  retenerPagina?: number;
  /** Se llama antes de armar cada página de propuestas: permite cambiar la lista entre páginas o, devolviendo una
   *  promesa, retener la respuesta. */
  antesDeServirPagina?: (peticion: { estado: string | null; desplazamiento: number }) => void | Promise<void>;
  /** Se llama antes de aplicar cada PATCH de un requisito: una promesa lo deja en vuelo; una `Response` lo rechaza. */
  antesDeDecidir?: () => void | Promise<void> | Response;
}

const ESTADOS_REVISION = ["validado_automaticamente", "pendiente_revision", "confirmado", "descartado"];

const copia = <T>(valor: T): T => JSON.parse(JSON.stringify(valor)) as T;

function json(cuerpo: unknown, status = 200): Response {
  return new Response(JSON.stringify(cuerpo), { status, headers: { "Content-Type": "application/json" } });
}

function problema(status: number, codigo: string, detalle: string, extra: Json = {}): Response {
  const cuerpo = { type: `https://secopilot.local/problemas/${codigo}`, title: codigo, status, detail: detalle, ...extra };
  return new Response(JSON.stringify(cuerpo), { status, headers: { "Content-Type": "application/problem+json" } });
}

function cuerpoDe(init: RequestInit | undefined): unknown {
  const cuerpo = init?.body;
  if (cuerpo === undefined || cuerpo === null) return null;
  if (typeof cuerpo === "string") return JSON.parse(cuerpo) as unknown;
  if (cuerpo instanceof FormData) return cuerpo;
  return cuerpo;
}

export function crearApiFalsa(opciones: OpcionesApi = {}) {
  const llamadas: Llamada[] = [];
  let cuenta: Json | null = opciones.conSesion ? copia(cuentaAdministracion) : null;
  let licitacion: Json | null = null;
  let documentos: Json[] = [];
  let requisitos: Json[] = [];
  let avanceIndice = -1; // -1: sin documentos ni trabajos
  let soltarPagina = () => {};
  const paginaSuelta = new Promise<void>((resolver) => {
    soltarPagina = resolver;
  });

  const sembrada = opciones.licitacion === "sembrada";
  const fallos = new Map<Operacion, () => Response>();
  const retenidas = new Map<Operacion, Promise<void>>();
  let creados = 0;

  if (sembrada) {
    licitacion = copia(borrador.licitacion) as unknown as Json;
    documentos = copia(borrador.documentos.elementos) as unknown as Json[];
    if (opciones.publicada) Object.assign(licitacion, { estado: "publicada", publicada_en: "2026-12-17T16:30:00Z" });
  }

  const corregir = (valor: unknown, usuario: unknown): Json => {
    const sistema = (valor as Json | null)?.sistema ?? null;
    return { sistema, usuario, efectivo: usuario ?? sistema };
  };

  const retirarFila = (documento: Json) =>
    Object.assign(documento, {
      vigencia: { ...((documento.vigencia as Json | null) ?? { sistema: null, usuario: null }), efectivo: "retirado" },
      trabajo_fallido_id: null,
    });

  /** Como la API real (operar-documentos): retirar o reemplazar un ZIP retira también lo que salió de él. */
  function retirarConHijos(documento: Json): Json {
    retirarFila(documento);
    for (const hijo of documentos.filter((d) => d.origen_zip_id === documento.id)) retirarConHijos(hijo);
    return documento;
  }

  const enCurso = (d: Json) =>
    (d.vigencia as Json | null)?.efectivo !== "retirado" && (d.estado === "en_cola" || d.estado === "en_procesamiento");

  /** El avance de la sembrada: con etapas mientras haya documentos en curso, para que la interfaz siga sondeando. */
  function avanceSembrado(): Json {
    const pendiente = documentos.filter((d) => enCurso(d) && d.estado === "en_cola").length;
    const en_curso = documentos.filter((d) => enCurso(d) && d.estado === "en_procesamiento").length;
    const total = pendiente + en_curso;
    return {
      ...avanceActual(),
      etapa_en_curso: total ? "lectura" : null,
      etapas: total ? [{ etapa: "lectura", pendiente, en_curso, hecho: 0, fallido: 0, total, fallidos: [] }] : [],
      documentos: documentos.map((d) => ({ documento_id: d.id, estado: d.estado, causa: d.causa_fallo })),
    };
  }

  /** Retiene o rechaza la operación si la prueba lo pidió; después, la 409 de una publicada. */
  async function antesDe(operacion: Operacion): Promise<Response | null> {
    await retenidas.get(operacion);
    const fallo = fallos.get(operacion);
    if (fallo) return fallo();
    return licitacion?.estado === "borrador" ? null : problema(409, "licitacion-publicada", "Solo lectura");
  }

  /** Las seis operaciones, como `backend/openapi.json`; `null` si la petición no es ninguna de ellas. */
  async function operar(metodo: string, resto: string, init?: RequestInit): Promise<Response | null> {
    if (resto === "" && metodo === "PATCH") {
      const rechazo = await antesDe("corregirFicha");
      if (rechazo) return rechazo;
      const cambios = cuerpoDe(init) as Json;
      const campos = Object.keys(cambios);
      if (campos.length === 0 || campos.some((c) => c !== "fecha_cierre" && c !== "presupuesto_oficial")) {
        return problema(422, "validacion", "Petición inválida");
      }
      for (const campo of campos) {
        const valor = cambios[campo] === null ? null : String(cambios[campo]);
        licitacion![campo] = corregir(licitacion![campo], valor);
      }
      return json(licitacion);
    }
    const reintento = /^\/trabajos\/([^/]+)\/reintentar$/.exec(resto);
    if (reintento && metodo === "POST") {
      const rechazo = await antesDe("reintentar");
      if (rechazo) return rechazo;
      const documento = documentos.find((d) => d.trabajo_fallido_id === reintento[1]);
      if (!documento) return problema(404, "trabajo-no-encontrado", "Sin trabajo");
      Object.assign(documento, { estado: "en_cola", causa_fallo: null, trabajo_fallido_id: null });
      return json({ trabajo_id: reintento[1], estado: "pendiente" }, 202);
    }
    const ruta = /^\/documentos\/([^/]+)(\/reextraer)?$/.exec(resto);
    if (!ruta) return null;
    const operacion: Operacion | null = ruta[2]
      ? metodo === "POST" ? "reextraer" : null
      : metodo === "PATCH" ? "corregirDocumento" : metodo === "PUT" ? "reemplazar" : metodo === "DELETE" ? "retirar" : null;
    if (!operacion) return null;
    const rechazo = await antesDe(operacion);
    if (rechazo) return rechazo;
    const documento = documentos.find((d) => d.id === ruta[1]);
    if (!documento) return problema(404, "documento-no-encontrado", "Sin documento");
    const retirado = (documento.vigencia as Json | null)?.efectivo === "retirado";

    if (operacion === "retirar") return json(retirarConHijos(documento));
    if (operacion === "corregirDocumento") {
      const cambios = cuerpoDe(init) as Json;
      const campos = Object.keys(cambios);
      const admitidos = ["rol", "version", "categorias", "vigencia"];
      if (campos.length === 0 || campos.some((c) => !admitidos.includes(c)) || cambios.vigencia === "retirado") {
        return problema(422, "validacion", "Petición inválida");
      }
      for (const campo of campos) documento[campo] = corregir(documento[campo], cambios[campo]);
      // Fijar el rol de un documento sin clasificar encola su extracción (clasificar-documentos).
      if (documento.estado === "sin_clasificar" && cambios.rol) {
        Object.assign(documento, { estado: "en_cola", causa_fallo: null, trabajo_fallido_id: null });
      }
      return json(documento);
    }
    if (retirado) return problema(409, "documento-retirado", "El documento está retirado");
    if (operacion === "reemplazar") {
      const formulario = cuerpoDe(init);
      const archivo = formulario instanceof FormData ? formulario.get("archivo") : null;
      if (!(archivo instanceof File)) return problema(422, "validacion", "Falta `archivo`");
      // Hereda rol, versión y categorías, del sistema y del usuario; la vigencia corregida, no (EBI-84).
      const nuevo: Json = {
        ...nuevoDocumento(archivo.name),
        rol: copia(documento.rol),
        version: copia(documento.version),
        categorias: copia(documento.categorias),
        vigencia: documento.rol ? { sistema: "vigente", usuario: null, efectivo: "vigente" } : null,
        reemplaza_a: documento.id,
      };
      retirarConHijos(documento).reemplazado_por = nuevo.id;
      documentos = [...documentos, nuevo];
      return json(nuevo, 201);
    }
    if (documento.tipo_contenido === "zip") return problema(409, "documento-no-reextraible", "Es un ZIP");
    if (documento.estado === "en_cola" || documento.estado === "en_procesamiento") {
      return problema(409, "documento-en-proceso", "El documento está en proceso");
    }
    Object.assign(documento, { estado: "en_cola", revision: Number(documento.revision) + 1 });
    return json(documento, 202);
  }

  function nuevoDocumento(nombre: string): Json {
    creados += 1;
    return { ...copia(documentoFijo), id: `77777777-7777-4777-8777-${String(creados).padStart(12, "0")}`, nombre };
  }

  if (opciones.licitacion === "procesada" || opciones.licitacion === "larga") {
    const larga = opciones.licitacion === "larga";
    licitacion = copia(licitacionFija);
    const paginas = larga ? 25 : 3;
    documentos = [{ ...copia(documentoFijo), estado: "procesado", paginas, paginas_sin_extraer: [] }];
    requisitos = copia(opciones.requisitos ?? (larga ? requisitosLargos.elementos : requisitosFijos.elementos)) as Json[];
    avanceIndice = avances.length - 1;
  }

  function avanceActual(): Json {
    if (avanceIndice < 0) {
      return {
        ambito: "licitacion",
        ambito_id: LICITACION_ID,
        version_ambito: 0,
        actualizado_en: "2026-12-17T15:00:00Z",
        etapa_en_curso: null,
        etapas: [],
        documentos: [],
      };
    }
    return copia(avances[avanceIndice]) as Json;
  }

  async function responder(metodo: string, ruta: string, consulta: URLSearchParams, init?: RequestInit) {
    const cabeceras = new Headers(init?.headers);
    // Como la API real (ADR-008 §3.8): toda operación que no es GET exige la cabecera, también iniciar sesión.
    if (metodo !== "GET" && cabeceras.get("X-Requested-With") !== "secopilot-web") {
      return problema(403, "csrf", "Falta la cabecera `X-Requested-With: secopilot-web`.");
    }
    if (ruta === "/api/v1/sesion") {
      if (metodo === "GET") return cuenta ? json(cuenta) : problema(401, "no-autenticado", "Sin sesión");
      if (metodo === "POST") {
        const { usuario, clave } = cuerpoDe(init) as { usuario: string; clave: string };
        if (usuario === "admin" && clave === CLAVE_ADMIN) {
          cuenta = copia(cuentaAdministracion);
          return json(cuenta);
        }
        return problema(401, "credenciales-invalidas", "Usuario o clave no válidos");
      }
      if (metodo === "DELETE") {
        if (!cuenta) return problema(401, "no-autenticado", "Sin sesión");
        cuenta = null;
        return new Response(null, { status: 204 });
      }
    }
    if (!cuenta) return problema(401, "no-autenticado", "Sin sesión");

    if (ruta === "/api/v1/secop/procesos" && metodo === "GET") {
      return consulta.get("codigo") === CODIGO ? json(copia(fichas)) : problema(404, "proceso-no-encontrado", "Sin fichas");
    }
    if (ruta === "/api/v1/licitaciones") {
      if (metodo === "GET") {
        if (!licitacion) return json({ elementos: [], total: 0 });
        const lista = copia(licitacionesFijas);
        lista.elementos[0].estado = String(licitacion.estado);
        return json(lista);
      }
      if (metodo === "POST") {
        const { codigo, url_proceso } = cuerpoDe(init) as { codigo: string; url_proceso: string };
        const ficha = fichas.fichas.find((f) => f.url === url_proceso);
        if (codigo !== CODIGO || !ficha) return problema(422, "ficha-no-encontrada", "La ficha no existe");
        licitacion = { ...copia(licitacionFija), ficha: copia(ficha) };
        return json(licitacion, 201);
      }
    }

    const base = `/api/v1/licitaciones/${LICITACION_ID}`;
    if (!licitacion || !ruta.startsWith(base)) return problema(404, "no-encontrado", `Sin ruta para ${metodo} ${ruta}`);
    const resto = ruta.slice(base.length);

    if (resto === "" && metodo === "GET") return json(licitacion);
    if (resto === "/documentos" && metodo === "GET") return json({ elementos: documentos, total: documentos.length });
    if (resto === "/documentos" && metodo === "POST") {
      if (licitacion.estado !== "borrador") return problema(409, "licitacion-publicada", "Solo lectura");
      const formulario = cuerpoDe(init);
      const archivos = formulario instanceof FormData ? formulario.getAll("archivos") : [];
      if (archivos.length === 0) return problema(422, "sin-archivos", "Falta `archivos`");
      const nombre = (archivos[0] as File).name;
      const documento = sembrada ? nuevoDocumento(nombre) : { ...copia(documentoFijo), nombre };
      documentos = sembrada ? [...documentos, documento] : [documento];
      if (!sembrada) avanceIndice = 0;
      return json({ guardados: [documento], rechazados: [] }, 201);
    }
    if (sembrada) {
      const respuesta = await operar(metodo, resto, init);
      if (respuesta) return respuesta;
    }
    if (sembrada && resto === "/avance" && metodo === "GET") {
      return json(avanceSembrado());
    }
    if (resto === "/avance" && metodo === "GET") {
      const avance = avanceActual();
      for (const d of avance.documentos as Json[]) {
        const doc = documentos.find((x) => x.id === d.documento_id);
        if (doc) doc.estado = d.estado;
      }
      if (avanceIndice === avances.length - 1 && requisitos.length === 0) {
        requisitos = copia(requisitosFijos.elementos) as Json[];
        for (const doc of documentos) Object.assign(doc, { paginas: 3, paginas_sin_extraer: [], calidad: 0.99 });
      }
      if (avanceIndice >= 0 && avanceIndice < avances.length - 1) avanceIndice += 1;
      return json(avance);
    }
    if (resto === "/requisitos" && metodo === "GET") {
      const estado = consulta.get("estado_revision");
      // Como `backend/openapi.json`: `limite` de 1 a 200 (50 por defecto), `desplazamiento` desde 0, `total` de todos
      // los que cumplen el filtro y el orden estable por documento y orden de aparición (el del fixture).
      const limite = Number(consulta.get("limite") ?? 50);
      const desplazamiento = Number(consulta.get("desplazamiento") ?? 0);
      if (
        !Number.isInteger(limite) ||
        limite < 1 ||
        limite > 200 ||
        !Number.isInteger(desplazamiento) ||
        desplazamiento < 0 ||
        (estado !== null && !ESTADOS_REVISION.includes(estado))
      ) {
        return problema(422, "validacion", "Petición inválida");
      }
      if (Math.floor(desplazamiento / limite) + 1 === opciones.retenerPagina) await paginaSuelta;
      await opciones.antesDeServirPagina?.({ estado, desplazamiento });
      const filtrados = estado === null ? requisitos : requisitos.filter((r) => r.estado_revision === estado);
      return json({ elementos: filtrados.slice(desplazamiento, desplazamiento + limite), total: filtrados.length });
    }
    if (resto === "/requisitos/confirmar-pendientes" && metodo === "POST") {
      if (licitacion.estado !== "borrador") return problema(409, "licitacion-publicada", "Solo lectura");
      const pendientes = requisitos.filter((r) => r.estado_revision === "pendiente_revision");
      for (const r of pendientes) Object.assign(r, { estado_revision: "confirmado", decidido_en: "2026-12-17T16:00:00Z" });
      return json({ confirmados: pendientes.length });
    }
    const patch = /^\/requisitos\/([^/]+)$/.exec(resto);
    if (patch && metodo === "PATCH") {
      const antes = opciones.antesDeDecidir?.();
      if (antes instanceof Response) return antes;
      await antes;
      const requisito = requisitos.find((r) => r.id === patch[1]);
      if (!requisito) return problema(404, "no-encontrado", "Sin requisito");
      if (licitacion.estado !== "borrador" || requisito.estado_revision !== "pendiente_revision") {
        return problema(409, "requisito-no-pendiente", "El requisito no está pendiente");
      }
      const cuerpo = cuerpoDe(init) as { accion: string; motivo?: string };
      if (cuerpo.accion === "descartar") {
        if (!cuerpo.motivo) return problema(422, "validacion", "Falta el motivo");
        Object.assign(requisito, { estado_revision: "descartado", motivo_descarte: cuerpo.motivo });
      } else if (cuerpo.accion === "confirmar") {
        Object.assign(requisito, { estado_revision: "confirmado", decidido_en: "2026-12-17T16:00:00Z" });
      } else {
        return problema(422, "validacion", "Acción no válida");
      }
      return json(requisito);
    }
    if (resto === "/publicar" && metodo === "POST") {
      const condiciones: string[] = [];
      if (documentos.length === 0) condiciones.push("sin_documentos_vigentes");
      if (documentos.some((d) => d.estado === "en_cola" || d.estado === "en_procesamiento")) {
        condiciones.push("documentos_en_proceso");
      }
      if (documentos.some((d) => d.estado === "sin_clasificar")) condiciones.push("documentos_sin_clasificar");
      if (requisitos.some((r) => r.estado_revision === "pendiente_revision")) condiciones.push("requisitos_pendientes");
      if (condiciones.length > 0) {
        return problema(409, "publicacion-no-permitida", "Falta algo para publicar", {
          condiciones_incumplidas: condiciones,
        });
      }
      licitacion = { ...licitacion, estado: "publicada", publicada_en: "2026-12-17T16:30:00Z" };
      return json(licitacion);
    }
    return problema(404, "no-encontrado", `Sin ruta para ${metodo} ${ruta}`);
  }

  const fetch = async (entrada: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const texto = typeof entrada === "string" ? entrada : entrada instanceof URL ? entrada.href : entrada.url;
    const url = new URL(texto, "http://localhost");
    const metodo = (init?.method ?? "GET").toUpperCase();
    llamadas.push({
      metodo,
      ruta: url.pathname,
      consulta: url.searchParams,
      cabeceras: new Headers(init?.headers),
      cuerpo: cuerpoDe(init),
    });
    return responder(metodo, url.pathname, url.searchParams, init);
  };

  return {
    fetch,
    llamadas,
    /** Deja llegar la página retenida con `retenerPagina`. */
    soltarPagina: () => soltarPagina(),
    /** Otra sesión de administración confirma una propuesta: cambia la lista sin que esta interfaz lo pida. */
    confirmarEnOtraSesion(requisitoId: string) {
      const requisito = requisitos.find((r) => r.id === requisitoId);
      if (!requisito) throw new Error(`sin requisito ${requisitoId}`);
      Object.assign(requisito, { estado_revision: "confirmado", decidido_en: "2026-12-17T16:00:00Z" });
    },
    /** La operación responde este error (`application/problem+json`) en vez de aplicarse. */
    fallar(operacion: Operacion, status: number, codigo: string, detalle: string, extra: Json = {}) {
      fallos.set(operacion, () => problema(status, codigo, detalle, extra));
    },
    /** La operación vuelve a aplicarse. */
    dejarDeFallar(operacion: Operacion) {
      fallos.delete(operacion);
    },
    /** El worker termina: lo que estaba en cola o en procesamiento queda `procesado`. */
    terminarTrabajos() {
      for (const d of documentos.filter(enCurso)) d.estado = "procesado";
    },
    /** La operación queda en vuelo hasta que la prueba llama a la función devuelta. */
    retener(operacion: Operacion): () => void {
      let soltar = () => {};
      retenidas.set(operacion, new Promise<void>((resolver) => (soltar = resolver)));
      return () => soltar();
    },
    /** Cambia datos del servidor antes de abrir la pantalla: un documento (por `id`) o la licitación. */
    cambiarDocumento(documentoId: string, cambios: Json) {
      const documento = documentos.find((d) => d.id === documentoId);
      if (!documento) throw new Error(`sin documento ${documentoId}`);
      Object.assign(documento, cambios);
    },
    cambiarLicitacion(cambios: Json) {
      Object.assign(licitacion!, cambios);
    },
    /** Llamadas a un método y ruta. */
    a(metodo: string, ruta: string): Llamada[] {
      return llamadas.filter((l) => l.metodo === metodo && l.ruta === ruta);
    },
  };
}
