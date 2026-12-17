/// <reference types="vitest/config" />
// Vite y Vitest (ADR-004, P5). En desarrollo, `/api` va por el proxy a la API local, así la cookie de sesión es del
// mismo origen y no hace falta CORS (ADR-008 §3.8). SECOPILOT_API_URL cambia el destino (por defecto, el de uvicorn).
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const api = process.env.SECOPILOT_API_URL ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    proxy: { "/api": { target: api, changeOrigin: false } },
  },
  test: {
    environment: "jsdom",
    include: ["src/**/*.test.{ts,tsx}"],
    exclude: ["e2e/**", "node_modules/**"],
    restoreMocks: true,
    unstubGlobals: true,
  },
});
