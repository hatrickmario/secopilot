// API simulada para las pruebas de aceptación de la interfaz (design.md de interfaz-administracion, respuesta 4).
// Responde como `backend/openapi.json` a partir de las respuestas fijas de `fixtures/` y guarda cada llamada para que
// las pruebas comprueben qué envió la interfaz. Sustituye a `fetch` con `vi.stubGlobal`; no hay MSW.
import avances from "./fixtures/avances.json";
import cuentaAdministracion from "./fixtures/cuenta-administracion.json";
import documentoFijo from "./fixtures/documento.json";
import fichas from "./fixtures/fichas.json";
import licitacionFija from "./fixtures/licitacion.json";
import licitacionesFijas from "./fixtures/licitaciones.json";
import requisitosLargos from "./fixtures/requisitos-250.json";
import requisitosFijos from "./fixtures/requisitos.json";

export const CLAVE_ADMIN = "SINT-clave-admin";
export const LICITACION_ID = licitacionFija.id;
export const CODIGO = licitacionFija.codigo;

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
   *  `larga`: como `procesada`, con 250 propuestas (formulario-descartar). */
  licitacion?: "nueva" | "procesada" | "larga";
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
      const documento = { ...copia(documentoFijo), nombre };
      documentos = [documento];
      avanceIndice = 0;
      return json({ guardados: [documento], rechazados: [] }, 201);
    }
    if (resto === "/avance" && metodo === "GET") {
      const avance = avanceActual();
      for (const d of avance.documentos as Json[]) {
        const doc = documentos.find((x) => x.id === d.documento_id);
        if (doc) doc.estado = d.estado;
      }
      if (avanceIndice === avances.length - 1 && requisitos.length === 0) {
        requisitos = copia(requisitosFijos.elementos) as Json[];
        for (const doc of documentos) Object.assign(doc, { paginas: 3, paginas_sin_extraer: [] });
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
    /** Llamadas a un método y ruta. */
    a(metodo: string, ruta: string): Llamada[] {
      return llamadas.filter((l) => l.metodo === metodo && l.ruta === ruta);
    },
  };
}
