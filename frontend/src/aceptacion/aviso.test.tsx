// interfaz-administracion · Requirement: Aviso de IA.
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it } from "vitest";

import { LICITACION_ID } from "./apiFalsa";
import { abrir } from "./preparar";

const AVISO = "El contenido que cargas se envía a servicios externos de IA. No cargues documentos confidenciales.";

// Sin `describe`: Vitest antepone su nombre al del caso en el JUnit y el check trace busca `[<change>:<slug>]` al
// principio del nombre.
it("[interfaz-administracion:aviso-al-adjuntar] el formulario de adjuntar muestra el aviso de IA", async () => {
  const usuario = userEvent.setup();
  abrir(`/licitaciones/${LICITACION_ID}`, { conSesion: true, licitacion: "procesada" });

  await usuario.click(await screen.findByRole("button", { name: "Adjuntar documentos" }));

  const formulario = screen.getByRole("form", { name: "Adjuntar documentos" });
  expect(formulario.textContent).toContain(AVISO);
  expect(screen.getByLabelText("Documentos PDF")).toBeTruthy();
});
