// e2e de navegador del flujo de administración (interfaz-administracion, tarea 1.6). Lo lanza un ingeniero con
// `make e2e-navegador` contra la API y el worker locales en modo `reproducir`, después de `make up` y
// `make cuentas`. Usa la ficha grabada de CO1.NTC.10633812 y el PDF SINT- que el objetivo deja en SINT_PLIEGO.
// Si la licitación ya existe en la base (otra corrida), se abre la existente: la API no admite dos por código.
import { expect, test, type Page } from "@playwright/test";

const CODIGO = "CO1.NTC.10633812";
const CLAVE = process.env.SECOPILOT_CLAVE_ADMIN ?? "";
const PLIEGO = process.env.SINT_PLIEGO ?? "";

async function entrar(page: Page) {
  await page.goto("/licitaciones");
  await expect(page.getByRole("heading", { name: "Iniciar sesión" })).toBeVisible();
  await page.getByLabel("Usuario").fill("admin");
  await page.getByLabel("Clave").fill(CLAVE);
  await page.getByRole("button", { name: "Entrar" }).click();
  await expect(page).toHaveURL(/\/licitaciones$/);
}

test("administración crea, procesa, revisa y publica una licitación", async ({ page }) => {
  expect(CLAVE, "falta SECOPILOT_CLAVE_ADMIN (lo pone el Makefile desde .env)").not.toBe("");
  expect(PLIEGO, "falta SINT_PLIEGO (lo pone `make e2e-navegador`)").not.toBe("");

  await entrar(page);
  const existente = page.getByRole("link", { name: CODIGO });
  if (await existente.count()) {
    await existente.click();
  } else {
    await page.getByRole("link", { name: "Nueva licitación" }).click();
    await page.getByLabel("Código del proceso").fill(CODIGO);
    await page.getByRole("button", { name: "Buscar en SECOP II" }).click();
    await page.getByRole("radiogroup", { name: "Fichas del proceso" }).getByRole("radio").first().check();
    await page.getByRole("button", { name: "Crear borrador" }).click();
  }
  await expect(page.getByRole("heading", { name: new RegExp(CODIGO) })).toBeVisible();

  if (await page.getByText("Borrador", { exact: true }).count()) {
    await page.getByRole("button", { name: "Adjuntar documentos" }).click();
    await expect(page.getByRole("form", { name: "Adjuntar documentos" })).toContainText(
      "El contenido que cargas se envía a servicios externos de IA.",
    );
    await page.getByLabel("Documentos PDF").setInputFiles(PLIEGO);
    await page.getByRole("button", { name: "Subir" }).click();

    const documentos = page.getByRole("table", { name: "Documentos" });
    await expect(documentos.getByRole("row").last()).toContainText("Procesado", { timeout: 150_000 });
    await expect(page.getByRole("region", { name: "Avance" })).toContainText("Procesamiento terminado");

    const propuestas = page.getByRole("table", { name: "Propuestas de requisitos" });
    await expect(propuestas.getByRole("row").nth(1)).toBeVisible();
    const selector = page.getByRole("combobox", { name: "Estado de revisión" });
    const recuento = page.getByRole("status", { name: "Recuento de propuestas" });
    await selector.selectOption({ label: "Pendiente de revisión" });
    await expect(recuento).toHaveText(/^\d+ de \d+$/);
    await selector.selectOption({ label: "Todos" });
    // La tabla se vuelve a pintar al llegar todas las páginas: hasta entonces no hay botones que contar.
    await expect(recuento).toHaveText(/^\d+ de \d+$/);
    await expect(propuestas.getByRole("row").nth(1)).toBeVisible();

    const descartar = propuestas.getByRole("button", { name: "Descartar" });
    if (await descartar.count()) {
      await descartar.first().click();
      await page.getByLabel("Motivo del descarte").fill("SINT no aplica a esta contratación");
      await page.getByRole("button", { name: "Confirmar descarte" }).click();
      await expect(propuestas).toContainText("Descartado");
    }
    await page.getByRole("button", { name: "Confirmar pendientes" }).click();
    await page.getByRole("button", { name: "Publicar" }).click();
  }

  await expect(page.getByText("Publicada", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Adjuntar documentos" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Publicar" })).toHaveCount(0);

  await page.getByRole("button", { name: "Cerrar sesión" }).click();
  await page.goto("/licitaciones");
  await expect(page.getByRole("heading", { name: "Iniciar sesión" })).toBeVisible();
});
