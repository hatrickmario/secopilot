// e2e de navegador de detalle-licitacion (EBI-101): lo que solo se ve en pantalla. Lo lanza un ingeniero con
// `make e2e-navegador`, con los mismos servicios que el flujo de administración. Siembra un borrador SINT- con sus
// ocho documentos en la base de desarrollo, sin modelo ni OCR (`backend/tests/e2e/sembrado.py`); lo limpia
// `make down`.
import { execFileSync } from "node:child_process";

import { expect, test } from "@playwright/test";

const CLAVE = process.env.SECOPILOT_CLAVE_ADMIN ?? "";

interface Sembrado {
  licitacion_id: string;
  codigo: string;
  documentos: Record<string, string>;
}

function sembrar(): Sembrado {
  const salida = execFileSync("uv", ["run", "--locked", "python", "-m", "tests.e2e.sembrado", "borrador-documentos"], {
    cwd: "../backend",
    encoding: "utf8",
  });
  return JSON.parse(salida.trim()) as Sembrado;
}

test("el detalle muestra ZIP, calidad, rechazados y avisos, y las correcciones siguen tras recargar", async ({
  page,
}) => {
  expect(CLAVE, "falta SECOPILOT_CLAVE_ADMIN (lo pone el Makefile desde .env)").not.toBe("");
  const sembrada = sembrar();

  await page.goto("/licitaciones");
  await page.getByLabel("Usuario").fill("admin");
  await page.getByLabel("Clave").fill(CLAVE);
  await page.getByRole("button", { name: "Entrar" }).click();
  await expect(page).toHaveURL(/\/licitaciones$/);
  await page.goto(`/licitaciones/${sembrada.licitacion_id}`);
  await expect(page.getByRole("heading", { name: new RegExp(sembrada.codigo) })).toBeVisible();

  const fila = (papel: string) => page.locator(`tr[id="documento-${sembrada.documentos[papel]}"]`);
  await expect(fila("desde_zip")).toContainText("SINT-anexos.zip/SINT-anexo-tecnico-1.pdf");
  await expect(fila("deficiente").getByText("Lectura deficiente")).toBeVisible();
  await expect(page.getByRole("region", { name: "Rechazados" })).toContainText("SINT-formato.doc");
  await expect(page.getByRole("region", { name: "Avisos" }).getByRole("listitem")).toHaveCount(3);

  const version = fila("proyecto").getByRole("cell").nth(2);
  await expect(version).toHaveText("Proyecto");
  await fila("proyecto").getByRole("button", { name: "Corregir", exact: true }).click();
  const documento = page.getByRole("form", { name: "Corregir documento" });
  await expect(documento).toBeInViewport();
  await documento.getByRole("combobox", { name: "Versión" }).selectOption({ label: "Única" });
  await documento.getByRole("button", { name: "Guardar" }).click();
  await expect(version).toHaveText("Única (corregido)");

  // Los formularios de la última fila también quedan a la vista.
  await fila("sin_clasificar").getByRole("button", { name: "Retirar", exact: true }).click();
  const dialogo = page.getByRole("alertdialog");
  await expect(dialogo).toBeInViewport();
  await dialogo.getByRole("button", { name: "Cancelar" }).click();

  await page.getByRole("button", { name: "Corregir ficha" }).click();
  const ficha = page.getByRole("form", { name: "Corregir ficha" });
  await ficha.getByLabel("Presupuesto oficial").fill("200000000");
  await ficha.getByRole("button", { name: "Guardar" }).click();
  await expect(ficha).toHaveCount(0);

  await page.reload();
  await expect(version).toHaveText("Única (corregido)");
  await expect(page.getByLabel("Ficha", { exact: true })).toContainText("200.000.000 (corregido)");
});
