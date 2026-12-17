// interfaz-administracion · Requirement: Acceso con sesión (FR-33).
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it } from "vitest";

import { abrir } from "./preparar";

// Sin `describe`: Vitest antepone su nombre al del caso en el JUnit y el check trace busca `[<change>:<slug>]` al
// principio del nombre.
it("[interfaz-administracion:ruta-sin-sesion] /licitaciones sin sesión muestra el inicio de sesión", async () => {
  const api = abrir("/licitaciones");

  expect(await screen.findByRole("heading", { name: "Iniciar sesión" })).toBeTruthy();
  expect(screen.getByLabelText("Usuario")).toBeTruthy();
  expect(screen.getByLabelText("Clave")).toBeTruthy();
  expect(window.location.pathname).toBe("/entrar");
  expect(screen.queryByRole("table", { name: "Licitaciones" })).toBeNull();
  expect(api.a("GET", "/api/v1/licitaciones")).toHaveLength(0);
});

it("[interfaz-administracion:ruta-sin-sesion] tras iniciar sesión, administración llega al listado", async () => {
  const usuario = userEvent.setup();
  abrir("/licitaciones", { licitacion: "procesada" });

  await usuario.type(await screen.findByLabelText("Usuario"), "admin");
  await usuario.type(screen.getByLabelText("Clave"), "SINT-clave-admin");
  await usuario.click(screen.getByRole("button", { name: "Entrar" }));

  const tabla = await screen.findByRole("table", { name: "Licitaciones" });
  expect(tabla.textContent).toContain("SINT-PROC-001");
  expect(window.location.pathname).toBe("/licitaciones");
});

it("[interfaz-administracion:ruta-sin-sesion] una clave errónea no abre la sesión", async () => {
  const usuario = userEvent.setup();
  abrir("/licitaciones");

  await usuario.type(await screen.findByLabelText("Usuario"), "admin");
  await usuario.type(screen.getByLabelText("Clave"), "SINT-otra");
  await usuario.click(screen.getByRole("button", { name: "Entrar" }));

  expect((await screen.findByRole("alert")).textContent).toContain("Usuario o clave no válidos");
  expect(screen.getByRole("heading", { name: "Iniciar sesión" })).toBeTruthy();
});

it("[interfaz-administracion:tras-cerrar-sesion] tras cerrar sesión, /licitaciones vuelve al inicio de sesión", async () => {
  const usuario = userEvent.setup();
  const api = abrir("/licitaciones", { conSesion: true, licitacion: "procesada" });

  await screen.findByRole("table", { name: "Licitaciones" });
  await usuario.click(screen.getByRole("button", { name: "Cerrar sesión" }));

  expect(await screen.findByRole("heading", { name: "Iniciar sesión" })).toBeTruthy();
  const cierres = api.a("DELETE", "/api/v1/sesion");
  expect(cierres).toHaveLength(1);
  expect(cierres[0].cabeceras.get("X-Requested-With")).toBe("secopilot-web");

  window.history.pushState(null, "", "/licitaciones");
  window.dispatchEvent(new PopStateEvent("popstate"));
  expect(await screen.findByRole("heading", { name: "Iniciar sesión" })).toBeTruthy();
  expect(screen.queryByRole("table", { name: "Licitaciones" })).toBeNull();
});
