import { describe, expect, it } from "vitest";

import { etiqueta, etiquetaCumplimiento } from "./etiquetas";

describe("etiqueta", () => {
  it("traduce los valores de la API a la etiqueta del PRD", () => {
    expect(etiqueta("pendiente_revision")).toBe("Pendiente de revisión");
    expect(etiqueta("documento_obligatorio")).toBe("Documento obligatorio");
    expect(etiqueta("error_lectura")).toBe("Lectura fallida");
    expect(etiqueta("extraccion")).toBe("Extracción");
  });

  it("deja tal cual un valor sin etiqueta y pone una raya si no hay valor", () => {
    expect(etiqueta("estado_nuevo")).toBe("estado_nuevo");
    expect(etiqueta(null)).toBe("—");
    expect(etiqueta(undefined)).toBe("—");
  });
});

describe("etiquetaCumplimiento", () => {
  it("usa la etiqueta del PRD y «En análisis» sin valoración", () => {
    const esperadas = {
      cumple: "Cumple",
      no_cumple: "No cumple",
      insuficiente: "Insuficiente",
      sin_evidencia: "Sin evidencia",
      incierto: "Incierto",
      no_analizado: "No analizado",
    };
    for (const [valor, texto] of Object.entries(esperadas)) expect(etiquetaCumplimiento(valor)).toBe(texto);
    expect(etiquetaCumplimiento(null)).toBe("En análisis");
    expect(etiqueta("enviada")).toBe("Enviada");
  });
});
