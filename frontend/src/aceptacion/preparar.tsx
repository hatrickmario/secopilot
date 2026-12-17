// Arranque común de las pruebas de aceptación: la API simulada en lugar de `fetch` y la aplicación abierta en una
// ruta, como la abriría el navegador. Solo se usa la entrada pública `Aplicacion` (caja negra).
import { cleanup, render } from "@testing-library/react";
import { afterEach, vi } from "vitest";

import { Aplicacion } from "../Aplicacion";
import { crearApiFalsa, type OpcionesApi } from "./apiFalsa";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  window.history.replaceState(null, "", "/");
});

export function abrir(ruta: string, opciones: OpcionesApi = {}) {
  const api = crearApiFalsa(opciones);
  vi.stubGlobal("fetch", api.fetch);
  window.history.pushState(null, "", ruta);
  render(<Aplicacion />);
  return api;
}
