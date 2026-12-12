# Spike S0-06 · Extracción de requisitos con salida JSON estricta


Modelo `claude-haiku-5-5`, esfuerzo `medium`, `max_tokens` 16000, salida con `output_config.format` (JSON Schema estricto). Una llamada por página, páginas 10 a 19 del pliego definitivo de CO1.NTC.10633812 (secciones 2.1 a 2.9), leídas con pdfplumber. Este informe no contiene texto de requisitos.

## Puerta (nivel A)

| Medida | Valor | Umbral | Resultado |
|---|---|---|---|
| Llamadas con JSON válido al primer intento | 10 de 10 (100.0 %) | 100 % | cumple |
| Citas verificadas (subcadena de la página tras normalizar espacios) | 90 de 95 (94.7 %) | ≥ 95 % | no cumple |

**Puerta: NO superada.** Repetir con `SPIKE_MODELO=claude-sonnet-5-5` como referencia y abrir la revisión del ADR-008; S1-06 no empieza hasta que se decida.

## Otras medidas

- Requisitos extraídos: 95.
- Requisitos que se descartarían por cita sin verificar (perdidos para el recall de H1): 5.
- Tokens: 32243 de entrada y 30790 de salida.
- Coste: 0.0186 USD, con 0.1 / 0.5 USD por millón de tokens de entrada / salida (precios de la documentación de Anthropic a 2026-11-03).
- Tiempo total: 118.8 s; media por página 11.9 s.
- Llamadas con error o sin terminar: 0.

| Página | JSON válido | Requisitos | Citas verificadas | Tokens entrada | Tokens salida | Segundos | stop_reason |
|---|---|---|---|---|---|---|---|
| 10 | sí | 9 | 9 | 3171 | 2883 | 12.1 | end_turn |
| 11 | sí | 9 | 9 | 2994 | 3184 | 12.5 | end_turn |
| 12 | sí | 14 | 14 | 3164 | 4176 | 14.9 | end_turn |
| 13 | sí | 17 | 17 | 3560 | 4631 | 16.5 | end_turn |
| 14 | sí | 6 | 6 | 3513 | 2345 | 9.3 | end_turn |
| 15 | sí | 8 | 8 | 3476 | 2693 | 9.5 | end_turn |
| 16 | sí | 10 | 10 | 3200 | 3549 | 13.1 | end_turn |
| 17 | sí | 6 | 6 | 2710 | 2296 | 8.1 | end_turn |
| 18 | sí | 10 | 7 | 3175 | 2729 | 10.2 | end_turn |
| 19 | sí | 6 | 4 | 3280 | 2304 | 12.6 | end_turn |

## Hallazgo al revisar las citas sin verificar

Las 5 citas sin verificar (3 en la página 18 y 2 en la 19) son filas de la tabla de indicadores financieros y organizacionales. pdfplumber extrae esa tabla intercalando las columnas por línea (la fórmula del oferente plural aparece en medio de la definición del indicador), así que la cita que devuelve el modelo, que reconstruye la celda, no es una subcadena contigua del texto extraído. No se observó ninguna cita inventada. Antes de repetir con otro modelo conviene probar la verificación con la lectura de tablas de pdfplumber (`extract_tables`) o por celda. Revisión hecha el 2026-12-11 en el Mac M5 Pro de 48 GB.

## Decisión

MJ acepta el diagnóstico de la tabla (2026-12-12). El 94,7 % de citas verificadas queda por debajo del 95 %, pero los 5 fallos se deben a cómo pdfplumber lee la tabla de indicadores, no al modelo. No se repite con Sonnet: Haiku 5.5 sigue como modelo de extracción. La lectura de tablas queda como riesgo para la ingesta. Con la precisión humana de 20/20, S0-06 se da por cumplido.

## Parte humana (nivel B)

`docs/spikes/extraccion-muestra.csv` tiene 20 requisitos elegidos con semilla 20261213. No abrir hasta terminar la anotación a ciegas del piloto (S0-08). Cada ingeniero marca `correcto_ing1` o `correcto_ing2` con sí o no: «correcto» es una exigencia real al proponente, con texto fiel y tipo y categoría acertados.

- Precisión: **20/20 (100 %)**, revisada por MJ el 2026-12-12. El CSV no se versiona (contiene texto del pliego) y queda en el Mac de MJ.
- Discrepancias entre los dos ingenieros: no aplica. La revisión la hizo un solo ingeniero (revisión en solitario); no hay segunda anotación.

## Esquema JSON usado

```json
{
  "type": "object",
  "properties": {
    "requisitos": {
      "type": "array",
      "items": {
        "type": "object",
        "properties": {
          "texto_literal": {
            "type": "string"
          },
          "pagina": {
            "type": "integer"
          },
          "tipo": {
            "type": "string",
            "enum": [
              "habilitante",
              "documento_obligatorio",
              "criterio_ponderable",
              "especificacion_tecnica"
            ]
          },
          "categoria": {
            "type": "string",
            "enum": [
              "juridica",
              "financiera",
              "tecnica",
              "experiencia",
              "equipo_de_trabajo",
              "documental"
            ]
          },
          "umbral": {
            "anyOf": [
              {
                "type": "null"
              },
              {
                "type": "object",
                "properties": {
                  "magnitud": {
                    "type": "string"
                  },
                  "operador": {
                    "type": "string",
                    "enum": [
                      ">=",
                      ">",
                      "<=",
                      "<",
                      "=",
                      "entre"
                    ]
                  },
                  "valor": {
                    "type": "number"
                  },
                  "unidad": {
                    "type": "string"
                  }
                },
                "required": [
                  "magnitud",
                  "operador",
                  "valor",
                  "unidad"
                ],
                "additionalProperties": false
              }
            ]
          }
        },
        "required": [
          "texto_literal",
          "pagina",
          "tipo",
          "categoria",
          "umbral"
        ],
        "additionalProperties": false
      }
    }
  },
  "required": [
    "requisitos"
  ],
  "additionalProperties": false
}
```
