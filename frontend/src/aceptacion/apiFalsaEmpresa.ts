// API simulada del flujo de empresa (interfaz-empresa), como la de administración: responde como
// `backend/openapi.json` a partir de `fixtures/` y guarda cada llamada.
import avancesPostulacion from "./fixtures/avances-postulacion.json";
import cuentaEmpresa from "./fixtures/cuenta-empresa.json";
import licitacionFija from "./fixtures/licitacion.json";
import licitacionesFijas from "./fixtures/licitaciones.json";
import postulacionFija from "./fixtures/postulacion.json";
import resultadosFijos from "./fixtures/resultados.json";
import type { Llamada } from "./apiFalsa";

export const CLAVE_SINT_A = "SINT-clave-a";
export const POSTULACION_ID = postulacionFija.id;
export const REQUISITOS = postulacionFija.requisitos.map((r) => r.requisito_id);

type Json = Record<string, unknown>;

export interface OpcionesEmpresa {
  conSesion?: boolean;
  /** `ninguna`: aún no se ha aplicado; `borrador`: aplicada y sin evidencias; `analizada`: enviada y valorada. */
  postulacion?: "ninguna" | "borrador" | "analizada";
  /** La valoración del segundo requisito falló: `no_analizado` con su causa y sin explicación. */
  conFallo?: boolean;
}

const copia = <T>(valor: T): T => JSON.parse(JSON.stringify(valor)) as T;
const SIGUIENTE: Record<string, string> = { en_cola: "en_procesamiento", en_procesamiento: "procesado" };

function json(cuerpo: unknown, status = 200): Response {
  return new Response(JSON.stringify(cuerpo), { status, headers: { "Content-Type": "application/json" } });
}

function problema(status: number, codigo: string, detalle: string): Response {
  const cuerpo = { type: `https://secopilot.local/problemas/${codigo}`, title: codigo, status, detail: detalle };
  return new Response(JSON.stringify(cuerpo), { status, headers: { "Content-Type": "application/problem+json" } });
}

export function crearApiEmpresa(opciones: OpcionesEmpresa = {}) {
  const llamadas: Llamada[] = [];
  let cuenta: Json | null = opciones.conSesion ? copia(cuentaEmpresa) : null;
  const licitacion = { ...copia(licitacionFija), estado: "publicada", publicada_en: "2026-12-17T16:30:00Z" };
  let postulacion: typeof postulacionFija | null = null;
  const documentos: Json[] = [];
  let avanceIndice = -1;

  if (opciones.postulacion === "borrador") postulacion = copia(postulacionFija);
  if (opciones.postulacion === "analizada") {
    postulacion = { ...copia(postulacionFija), estado: "enviada" };
    avanceIndice = avancesPostulacion.length - 1;
  }

  const analizada = () => avanceIndice === avancesPostulacion.length - 1;

  async function responder(metodo: string, ruta: string, init?: RequestInit): Promise<Response> {
    const cabeceras = new Headers(init?.headers);
    if (ruta === "/api/v1/sesion") {
      if (metodo === "GET") return cuenta ? json(cuenta) : problema(401, "no-autenticado", "Sin sesión");
      if (metodo === "POST") {
        const { usuario, clave } = JSON.parse(String(init?.body)) as { usuario: string; clave: string };
        if (usuario === "SINT-A" && clave === CLAVE_SINT_A) {
          cuenta = copia(cuentaEmpresa);
          return json(cuenta);
        }
        return problema(401, "credenciales-invalidas", "Usuario o clave no válidos");
      }
      if (metodo === "DELETE") {
        cuenta = null;
        return new Response(null, { status: 204 });
      }
    }
    if (!cuenta) return problema(401, "no-autenticado", "Sin sesión");
    if (metodo !== "GET" && cabeceras.get("X-Requested-With") !== "secopilot-web") {
      return problema(403, "csrf", "Falta la cabecera `X-Requested-With: secopilot-web`.");
    }

    if (ruta === "/api/v1/licitaciones" && metodo === "GET") {
      const lista = copia(licitacionesFijas);
      lista.elementos[0].estado = "publicada";
      return json(lista);
    }
    if (ruta === `/api/v1/licitaciones/${licitacion.id}` && metodo === "GET") return json(licitacion);
    if (ruta === "/api/v1/postulaciones") {
      if (metodo === "GET") return json({ elementos: postulacion ? [postulacion] : [], total: postulacion ? 1 : 0 });
      if (metodo === "POST") {
        const { licitacion_id } = JSON.parse(String(init?.body)) as { licitacion_id: string };
        if (licitacion_id !== licitacion.id) return problema(404, "no-encontrado", "Sin licitación");
        if (postulacion) return json(postulacion, 200);
        postulacion = copia(postulacionFija);
        return json(postulacion, 201);
      }
    }
    if (ruta === "/api/v1/repositorio/documentos" && metodo === "GET") {
      const respuesta = json({ elementos: copia(documentos), total: documentos.length });
      for (const d of documentos) d.estado = SIGUIENTE[String(d.estado)] ?? d.estado;
      return respuesta;
    }

    const base = `/api/v1/postulaciones/${POSTULACION_ID}`;
    if (!postulacion || !ruta.startsWith(base)) return problema(404, "no-encontrado", `Sin ruta para ${metodo} ${ruta}`);
    const resto = ruta.slice(base.length);

    if (resto === "" && metodo === "GET") return json(postulacion);
    const evidencias = /^\/requisitos\/([^/]+)\/evidencias$/.exec(resto);
    if (evidencias && metodo === "POST") {
      if (postulacion.estado !== "borrador") return problema(409, "postulacion-enviada", "Solo lectura");
      const requisito = postulacion.requisitos.find((r) => r.requisito_id === evidencias[1]);
      if (!requisito) return problema(404, "no-encontrado", "Sin requisito");
      const archivos = init?.body instanceof FormData ? init.body.getAll("archivos") : [];
      if (archivos.length === 0) return problema(422, "sin-archivos", "Falta `archivos`");
      const guardados = archivos.map((archivo, i) => {
        const id = `77777777-7777-4777-8777-${String(documentos.length + i + 1).padStart(12, "0")}`;
        return { id, nombre: (archivo as File).name, huella_sha256: "a".repeat(64), tamano_bytes: 1000, estado: "en_cola" };
      });
      documentos.push(...guardados);
      (requisito.evidencias as string[]).push(...guardados.map((g) => g.id));
      postulacion.sin_evidencia = postulacion.requisitos.filter((r) => r.evidencias.length === 0).length;
      return json({ guardados: guardados.map((g) => ({ ...g, existente: false })), rechazados: [] }, 201);
    }
    if (resto === "/confirmar" && metodo === "POST") {
      if (postulacion.estado !== "borrador") return problema(409, "postulacion-enviada", "Ya confirmada");
      if (documentos.some((d) => d.estado !== "procesado")) {
        return problema(409, "evidencias-en-proceso", "Hay evidencias sin procesar");
      }
      postulacion = { ...postulacion, estado: "enviada" };
      avanceIndice = 0;
      return json({ ejecucion_id: "88888888-8888-4888-8888-888888888888" }, 202);
    }
    if (resto === "/avance" && metodo === "GET") {
      if (avanceIndice < 0) {
        return json({ ambito: "postulacion", ambito_id: POSTULACION_ID, version_ambito: 0, actualizado_en: "2026-12-17T17:00:00Z", etapa_en_curso: null, etapas: [], documentos: [] });
      }
      const avance = copia(avancesPostulacion[avanceIndice]);
      if (avanceIndice < avancesPostulacion.length - 1) avanceIndice += 1;
      return json(avance);
    }
    if (resto === "/resultados" && metodo === "GET") {
      if (analizada()) {
        const resultados = copia(resultadosFijos);
        if (opciones.conFallo) {
          Object.assign(resultados.elementos[1], {
            estado: "no_analizado",
            origen: null,
            motivo: "modelo:grabacion_faltante",
            explicacion: null,
            cita_evidencia: null,
            confianza: null,
          });
        }
        return json(resultados);
      }
      const elementos = resultadosFijos.elementos.map((r) => ({
        ...r,
        estado: null,
        origen: null,
        motivo: null,
        explicacion: null,
        cita_evidencia: null,
        confianza: null,
      }));
      return json({ elementos, total: elementos.length });
    }
    return problema(404, "no-encontrado", `Sin ruta para ${metodo} ${ruta}`);
  }

  const fetch = async (entrada: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const texto = typeof entrada === "string" ? entrada : entrada instanceof URL ? entrada.href : entrada.url;
    const url = new URL(texto, "http://localhost");
    const metodo = (init?.method ?? "GET").toUpperCase();
    let cuerpo: unknown = init?.body ?? null;
    if (typeof cuerpo === "string") cuerpo = JSON.parse(cuerpo) as unknown;
    llamadas.push({ metodo, ruta: url.pathname, consulta: url.searchParams, cabeceras: new Headers(init?.headers), cuerpo });
    return responder(metodo, url.pathname, init);
  };

  return {
    fetch,
    llamadas,
    a(metodo: string, ruta: string): Llamada[] {
      return llamadas.filter((l) => l.metodo === metodo && l.ruta === ruta);
    },
  };
}
