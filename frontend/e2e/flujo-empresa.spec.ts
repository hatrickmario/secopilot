// e2e de navegador del flujo de empresa (interfaz-empresa, tarea 1.5). Como el de administración, lo lanza un
// ingeniero con `make e2e-navegador`; necesita la licitación de CO1.NTC.10633812 publicada, que deja
// flujo-administracion.spec.ts (Playwright los ejecuta en orden, con un solo worker). Como en G3, sube los
// certificados de existencia y de experiencia de SINT-A, que el objetivo deja en SINT_EXISTENCIA y SINT_EXPERIENCIA.
import { expect, test } from "@playwright/test";

const CODIGO = "CO1.NTC.10633812";
const CLAVE = process.env.SECOPILOT_CLAVE_SINT_A ?? "";
const EVIDENCIAS = [
  // Cada certificado va al requisito que respalda; la fila se reconoce por su texto literal.
  { requisito: /certificado de existencia y representación legal/, archivo: process.env.SINT_EXISTENCIA ?? "" },
  { requisito: /experiencia con máximo tres \(3\) contratos/, archivo: process.env.SINT_EXPERIENCIA ?? "" },
];

test("la empresa aplica, carga evidencias, confirma y ve el resultado", async ({ page }) => {
  expect(CLAVE, "falta SECOPILOT_CLAVE_SINT_A (lo pone el Makefile desde .env)").not.toBe("");
  for (const { archivo } of EVIDENCIAS) {
    expect(archivo, "faltan SINT_EXISTENCIA y SINT_EXPERIENCIA (los pone `make e2e-navegador`)").not.toBe("");
  }

  await page.goto("/catalogo");
  await page.getByLabel("Usuario").fill("SINT-A");
  await page.getByLabel("Clave").fill(CLAVE);
  await page.getByRole("button", { name: "Entrar" }).click();
  await expect(page).toHaveURL(/\/catalogo$/);

  const fila = page.getByRole("table", { name: "Licitaciones publicadas" }).getByRole("row", { name: new RegExp(CODIGO) });
  const aplicar = fila.getByRole("button", { name: "Aplicar" });
  if (await aplicar.count()) await aplicar.click();
  else await fila.getByRole("link", { name: "Ver postulación" }).click();
  const requisitos = page.getByRole("table", { name: "Requisitos de la postulación" });
  await expect(requisitos).toBeVisible();

  const confirmar = page.getByRole("button", { name: "Confirmar e iniciar análisis" });
  if (await confirmar.count()) {
    for (const { requisito, archivo } of EVIDENCIAS) {
      await requisitos.getByRole("row", { name: requisito }).getByRole("button", { name: "Cargar documentos" }).click();
      await expect(page.getByRole("form", { name: "Cargar documentos" })).toContainText(
        "El contenido que cargas se envía a servicios externos de IA.",
      );
      await page.getByLabel("Documentos PDF").setInputFiles(archivo);
      await page.getByRole("button", { name: "Subir" }).click();
      await expect(page.getByRole("form", { name: "Cargar documentos" })).toHaveCount(0);
    }
    await expect(confirmar).toBeEnabled({ timeout: 150_000 });
    await confirmar.click();
  } else {
    await page.getByRole("link", { name: "Ver resultado" }).click();
  }

  await expect(page).toHaveURL(/\/resultado$/);
  await expect(page.getByRole("region", { name: "Avance" })).toContainText("Procesamiento terminado", {
    timeout: 150_000,
  });
  const resultado = page.getByRole("table", { name: "Resultado por requisito" });
  await expect(resultado).toContainText("Sin evidencia");
  await expect(resultado).not.toContainText("En análisis");
});
