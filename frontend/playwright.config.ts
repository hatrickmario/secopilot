// e2e de navegador (P5): lo lanza un ingeniero con `make e2e-navegador`, nunca la CI en este sprint. Necesita
// `make up`, la API y el worker en modo `reproducir` y `make cuentas` (design.md de interfaz-administracion, resp. 6).
import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  timeout: 180_000,
  fullyParallel: false,
  workers: 1,
  reporter: "list",
  use: { baseURL: "http://127.0.0.1:5173", trace: "off" },
  webServer: {
    command: "npx vite --host 127.0.0.1 --port 5173 --strictPort",
    url: "http://127.0.0.1:5173",
    reuseExistingServer: true,
    timeout: 60_000,
  },
});
