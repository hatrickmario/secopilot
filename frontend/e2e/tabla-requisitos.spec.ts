// e2e de navegador de tabla-requisitos-completa (EBI-154, criterio de MJ del 18-dic): las filas de la tabla son el
// `total` de la API, sin filtro y con cada estado. Lo lanza un ingeniero con `make e2e-navegador`, con los mismos
// servicios que el flujo de administración. Siembra un borrador SINT- con 250 propuestas en la base de desarrollo, sin
// modelo ni OCR (`backend/tests/e2e/sembrado.py`); lo limpia `make down`.
import { execFileSync } from "node:child_process";

import { expect, test } from "@playwright/test";

const CLAVE = process.env.SECOPILOT_CLAVE_ADMIN ?? "";
const ESTADOS = [
  { estado: "validado_automaticamente", nombre: "Validado automáticamente" },
  { estado: "pendiente_revision", nombre: "Pendiente de revisión" },
  { estado: "confirmado", nombre: "Confirmado" },
  { estado: "descartado", nombre: "Descartado" },
  { estado: null, nombre: "Todos" },
];

function sembrar(): { licitacion_id: string; codigo: string } {
  const salida = execFileSync(
    "uv",
    ["run", "--locked", "python", "-m", "tests.e2e.sembrado", "licitacion-con-requisitos"],
    { cwd: "../backend", encoding: "utf8" },
  );
  return JSON.parse(salida.trim()) as { licitacion_id: string; codigo: string };
}

test("la tabla muestra las propuestas que cuenta la API, sin filtro y por estado", async ({ page }) => {
  expect(CLAVE, "falta SECOPILOT_CLAVE_ADMIN (lo pone el Makefile desde .env)").not.toBe("");
  const sembrada = sembrar();

  await page.goto("/licitaciones");
  await page.getByLabel("Usuario").fill("admin");
  await page.getByLabel("Clave").fill(CLAVE);
  await page.getByRole("button", { name: "Entrar" }).click();
  await expect(page).toHaveURL(/\/licitaciones$/);
  await page.goto(`/licitaciones/${sembrada.licitacion_id}`);
  await expect(page.getByRole("heading", { name: new RegExp(sembrada.codigo) })).toBeVisible();

  const selector = page.getByRole("combobox", { name: "Estado de revisión" });
  const recuento = page.getByRole("status", { name: "Recuento de propuestas" });
  const filas = page.getByRole("table", { name: "Propuestas de requisitos" }).locator('tr[data-fila="propuesta"]');

  for (const { estado, nombre } of ESTADOS) {
    await selector.selectOption({ label: nombre });
    const respuesta = await page.request.get(`/api/v1/licitaciones/${sembrada.licitacion_id}/requisitos`, {
      params: estado === null ? { limite: 1 } : { limite: 1, estado_revision: estado },
    });
    expect(respuesta.ok()).toBe(true);
    const { total } = (await respuesta.json()) as { total: number };
    expect(total).toBeGreaterThan(0);
    await expect(recuento).toHaveText(`${total} de ${total}`, { timeout: 30_000 });
    await expect(filas).toHaveCount(total);
  }
  await expect(filas).toHaveCount(250);

  // EBI-153 en una tabla larga: el formulario de la última pendiente queda a la vista.
  const ultimaPendiente = filas
    .filter({ has: page.getByRole("cell", { name: "Pendiente de revisión", exact: true }) })
    .last();
  await ultimaPendiente.getByRole("button", { name: "Descartar", exact: true }).click();
  await expect(page.getByRole("form", { name: "Descartar requisito" })).toBeInViewport();
});
