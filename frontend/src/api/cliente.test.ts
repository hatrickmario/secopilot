import { afterEach, describe, expect, it, vi } from "vitest";

import {
  alPerderSesion,
  confirmarPendientes,
  confirmarRequisito,
  ErrorApi,
  leerAvance,
  listarRequisitos,
  sesionActual,
} from "./cliente";

type Llamada = { url: string; init: RequestInit };

function simular(...respuestas: Response[]) {
  const llamadas: Llamada[] = [];
  vi.stubGlobal("fetch", async (url: string, init: RequestInit) => {
    llamadas.push({ url, init });
    const siguiente = respuestas.shift();
    if (!siguiente) throw new Error("sin respuesta preparada");
    return siguiente;
  });
  return llamadas;
}

const json = (cuerpo: unknown, status = 200, cabeceras: Record<string, string> = {}) =>
  new Response(JSON.stringify(cuerpo), { status, headers: { "Content-Type": "application/json", ...cabeceras } });

afterEach(() => vi.unstubAllGlobals());

describe("cliente de la API", () => {
  it("manda la cabecera CSRF solo en lo que no es GET", async () => {
    const llamadas = simular(json({ elementos: [], total: 0 }), json({ confirmados: 2 }));
    await listarRequisitos("L1", "pendiente_revision");
    await expect(confirmarPendientes("L1")).resolves.toEqual({ confirmados: 2 });

    expect(llamadas[0].url).toBe("/api/v1/licitaciones/L1/requisitos?limite=200&desplazamiento=0&estado_revision=pendiente_revision");
    expect(new Headers(llamadas[0].init.headers).has("X-Requested-With")).toBe(false);
    expect(llamadas[1].init.method).toBe("POST");
    expect(new Headers(llamadas[1].init.headers).get("X-Requested-With")).toBe("secopilot-web");
  });

  it("convierte una respuesta de error en ErrorApi con su problema", async () => {
    const problema = { type: "t", title: "x", status: 409, detail: "Falta algo", condiciones_incumplidas: ["requisitos_pendientes"] };
    simular(new Response(JSON.stringify(problema), { status: 409 }));
    const error = await confirmarPendientes("L1").catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ErrorApi);
    expect((error as ErrorApi).status).toBe(409);
    expect((error as ErrorApi).problema?.condiciones_incumplidas).toEqual(["requisitos_pendientes"]);
    expect((error as ErrorApi).message).toBe("Falta algo");
  });

  it("avisa de la sesión perdida con un 401, salvo al preguntar por la sesión", async () => {
    const aviso = vi.fn();
    const quitar = alPerderSesion(aviso);
    simular(new Response("{}", { status: 401 }), new Response("no es json", { status: 401 }));
    await expect(sesionActual()).resolves.toBeNull();
    expect(aviso).not.toHaveBeenCalled();
    await expect(listarRequisitos("L1")).rejects.toBeInstanceOf(ErrorApi);
    expect(aviso).toHaveBeenCalledTimes(1);
    quitar();
  });

  it("corta la carga de propuestas cuando una página llega vacía", async () => {
    const llamadas = simular(json({ elementos: [{ id: "a" }], total: 3 }), json({ elementos: [], total: 3 }));
    await expect(listarRequisitos("L1")).resolves.toEqual({ elementos: [{ id: "a" }], total: 3 });
    expect(llamadas.map((l) => new URL(l.url, "http://x").searchParams.get("desplazamiento"))).toEqual(["0", "1"]);
  });

  it("devuelve el total de la última página si cambia a media carga", async () => {
    const llamadas = simular(
      json({ elementos: [{ id: "a" }], total: 3 }),
      json({ elementos: [{ id: "b" }], total: 2 }),
    );
    await expect(listarRequisitos("L1")).resolves.toEqual({ elementos: [{ id: "a" }, { id: "b" }], total: 2 });
    expect(llamadas).toHaveLength(2);
  });

  it("confirma un requisito con un PATCH", async () => {
    const llamadas = simular(json({ id: "R 1" }));
    await confirmarRequisito("L1", "R 1");
    expect(llamadas[0].url).toBe("/api/v1/licitaciones/L1/requisitos/R%201");
    expect(llamadas[0].init.method).toBe("PATCH");
    expect(llamadas[0].init.body).toBe('{"accion":"confirmar"}');
  });

  it("reutiliza el último avance cuando la API responde 304", async () => {
    const avance = { ambito: "licitacion", etapas: [], documentos: [] };
    const llamadas = simular(json(avance, 200, { ETag: '"v1"' }), new Response(null, { status: 304 }));
    await expect(leerAvance("L2")).resolves.toEqual(avance);
    await expect(leerAvance("L2")).resolves.toEqual(avance);
    expect(new Headers(llamadas[1].init.headers).get("If-None-Match")).toBe('"v1"');
  });
});
