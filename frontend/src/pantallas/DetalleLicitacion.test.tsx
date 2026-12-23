import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";

import { Aplicacion } from "../Aplicacion";
import { crearApiFalsa, LICITACION_ID } from "../aceptacion/apiFalsa";

afterEach(() => {
  cleanup();
  window.history.replaceState(null, "", "/");
});

const base = `/api/v1/licitaciones/${LICITACION_ID}`;
const RECARGAS = [`${base}/documentos`, `${base}/avance`, `${base}/requisitos`];

test.each([
  ["cambios_concurrentes", 2],
  ["requisitos_pendientes", 1],
])("publicar rechazado por %s deja %i lectura(s) de cada lista", async (condicion, lecturas) => {
  const api = crearApiFalsa({ conSesion: true, licitacion: "procesada" });
  const gets: string[] = [];
  vi.stubGlobal("fetch", (entrada: RequestInfo | URL, init?: RequestInit) => {
    const ruta = new URL(String(entrada), window.location.origin).pathname;
    if ((init?.method ?? "GET") === "GET") gets.push(ruta);
    if (ruta !== `${base}/publicar`) return api.fetch(entrada, init);
    const problema = {
      type: "https://secopilot.local/problemas/publicacion-no-permitida",
      title: "SINT",
      status: 409,
      detail: "SINT no se puede publicar",
      condiciones_incumplidas: [condicion],
    };
    const cabeceras = { "Content-Type": "application/problem+json" };
    return Promise.resolve(new Response(JSON.stringify(problema), { status: 409, headers: cabeceras }));
  });
  window.history.pushState(null, "", `/licitaciones/${LICITACION_ID}`);
  render(<Aplicacion />);
  await screen.findByRole("table", { name: "Propuestas de requisitos" });

  await userEvent.click(screen.getByRole("button", { name: "Publicar" }));
  await screen.findByRole("alert");

  await waitFor(() => {
    for (const ruta of RECARGAS) expect(gets.filter((g) => g === ruta)).toHaveLength(lecturas);
  });
});
