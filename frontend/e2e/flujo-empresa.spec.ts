// e2e de navegador del flujo de empresa (interfaz-empresa, tarea 1.5). Como el de administración, lo lanza un
// ingeniero con `make e2e-navegador`; necesita la licitación de CO1.NTC.10633812 publicada, que deja
// flujo-administracion.spec.ts (Playwright los ejecuta en orden, con un solo worker). Como evidencia sube el PDF
// SINT- de SINT_PLIEGO, el único que prepara el objetivo: la prueba comprueba el recorrido, no la valoración.
import { expect, test } from "@playwright/test";

const CODIGO = "CO1.NTC.10633812";
const CLAVE = process.env.SECOPILOT_CLAVE_SINT_A ?? "";
const PLIEGO = process.env.SINT_PLIEGO ?? "";

test("la empresa aplica, carga evidencias, confirma y ve el resultado", async ({ page }) => {
  expect(CLAVE, "falta SECOPILOT_CLAVE_SINT_A (lo pone el Makefile desde .env)").not.toBe("");
  expect(PLIEGO, "falta SINT_PLIEGO (lo pone `make e2e-navegador`)").not.toBe("");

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
    for (const indice of [0, 1]) {
      await requisitos.getByRole("button", { name: "Cargar documentos" }).nth(indice).click();
      await expect(page.getByRole("form", { name: "Cargar documentos" })).toContainText(
        "El contenido que cargas se envía a servicios externos de IA.",
      );
      await page.getByLabel("Documentos PDF").setInputFiles(PLIEGO);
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
