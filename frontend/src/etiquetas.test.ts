import { describe, expect, it } from "vitest";

import { etiqueta } from "./etiquetas";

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
