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

  const desplazamientos = (llamadas: Llamada[]) =>
    llamadas.map((l) => new URL(l.url, "http://x").searchParams.get("desplazamiento"));
  const pagina = (total: number, ...ids: string[]) => json({ elementos: ids.map((id) => ({ id })), total });

  it.each([
    ["cambia el total", pagina(2, "c")],
    ["se repite una propuesta", pagina(3, "a")],
    ["llega vacía antes de tiempo", pagina(3)],
  ])("vuelve a la primera página si %s", async (_caso, segunda) => {
    const llamadas = simular(pagina(3, "a", "b"), segunda, pagina(2, "b", "c"));
    await expect(listarRequisitos("L1")).resolves.toEqual({ elementos: [{ id: "b" }, { id: "c" }], total: 2 });
    expect(desplazamientos(llamadas)).toEqual(["0", "2", "0"]);
  });

  it("falla, sin devolver una lista parcial, si la lista cambia en los tres intentos", async () => {
    const intento = () => [pagina(3, "a"), pagina(4, "b")];
    const llamadas = simular(...intento(), ...intento(), ...intento());
    await expect(listarRequisitos("L1")).rejects.toThrow("cambió mientras se cargaba");
    expect(desplazamientos(llamadas)).toEqual(["0", "1", "0", "1", "0", "1"]);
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
