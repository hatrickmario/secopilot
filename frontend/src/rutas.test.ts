import { describe, expect, it } from "vitest";

import { navegar, resolver } from "./rutas";

describe("resolver", () => {
  it("reconoce las rutas de la aplicación", () => {
    expect(resolver("/entrar")).toEqual({ pantalla: "entrar" });
    expect(resolver("/licitaciones")).toEqual({ pantalla: "licitaciones" });
    expect(resolver("/licitaciones/")).toEqual({ pantalla: "licitaciones" });
    expect(resolver("/licitaciones/nueva")).toEqual({ pantalla: "nueva-licitacion" });
    expect(resolver("/licitaciones/abc-1")).toEqual({ pantalla: "licitacion", id: "abc-1" });
    expect(resolver("/catalogo")).toEqual({ pantalla: "catalogo" });
    expect(resolver("/postulaciones/p-1")).toEqual({ pantalla: "postulacion", id: "p-1" });
    expect(resolver("/postulaciones/p-1/resultado")).toEqual({ pantalla: "resultado", id: "p-1" });
  });

  it("marca como desconocida cualquier otra ruta", () => {
    expect(resolver("/")).toEqual({ pantalla: "desconocida" });
    expect(resolver("/licitaciones/a/b")).toEqual({ pantalla: "desconocida" });
  });
});

describe("navegar", () => {
  it("cambia la ruta y avisa a quien escucha", () => {
    let avisos = 0;
    const contar = () => (avisos += 1);
    window.addEventListener("secopilot:ruta", contar);
    navegar("/licitaciones");
    navegar("/licitaciones");
    navegar("/entrar", { reemplazar: true });
    window.removeEventListener("secopilot:ruta", contar);
    expect(window.location.pathname).toBe("/entrar");
    expect(avisos).toBe(2);
  });
});
