# Spike S1-11b · IDF compartido de Qdrant (opción A del PR #76)

Generado por `spikes/idf/medir_idf.py` con modelos deterministas en 15 s. Datos sintéticos `SINT-`: 14 requisitos con sus respuestas sembradas en SINT-A, que vincula todos sus documentos a cada requisito (como la rutina S1-11b-valoracion).

| SINT-A | Escenario | Fragmentos en la colección | recall@20 (fusión) | recall@6 (fusión, sin reordenar) | recall@6 (al modelo) | iguales@6 frente a «sola» |
|---|---|---|---|---|---|---|
| 10 documentos, 23 páginas | sola: solo SINT-A en la colección | 60 | 1.00 | 0.86 | 0.86 | 1.00 |
| 10 documentos, 23 páginas | mixta-20: SINT-A y 20 empresas de otros sectores | 1365 | 1.00 | 0.93 | 0.93 | 0.98 |
| 10 documentos, 23 páginas | software-20: SINT-A y 20 empresas de software (el peor caso para el IDF) | 1360 | 1.00 | 0.93 | 0.93 | 0.99 |
| 10 documentos, 23 páginas | mixta-100: SINT-A y 100 empresas de todos los sectores | 6955 | 1.00 | 0.93 | 0.93 | 0.99 |
| 38 documentos, 94 páginas | sola: solo SINT-A en la colección | 273 | 0.93 | 0.86 | 0.93 | 1.00 |
| 38 documentos, 94 páginas | mixta-20: SINT-A y 20 empresas de otros sectores | 1578 | 0.93 | 0.86 | 0.86 | 0.93 |
| 38 documentos, 94 páginas | software-20: SINT-A y 20 empresas de software (el peor caso para el IDF) | 1573 | 0.93 | 0.86 | 0.86 | 0.90 |
| 38 documentos, 94 páginas | mixta-100: SINT-A y 100 empresas de todos los sectores | 7168 | 0.93 | 0.86 | 0.86 | 0.93 |

Requisitos cuyos 6 fragmentos al modelo cambian frente a «sola», y los que cambian de recall:

- 10 documentos, 23 páginas, mixta-20: cambian experiencia, p-capacidad-juridica; recall@6 al modelo distinto en p-capacidad-juridica 0.00 → 1.00
- 10 documentos, 23 páginas, software-20: cambian p-capacidad-juridica; recall@6 al modelo distinto en p-capacidad-juridica 0.00 → 1.00
- 10 documentos, 23 páginas, mixta-100: cambian p-capacidad-juridica; recall@6 al modelo distinto en p-capacidad-juridica 0.00 → 1.00
- 38 documentos, 94 páginas, mixta-20: cambian iso, p-capacidad-juridica; recall@6 al modelo distinto en p-capacidad-juridica 1.00 → 0.00
- 38 documentos, 94 páginas, software-20: cambian objeto-social, iso, director, p-capacidad-juridica; recall@6 al modelo distinto en p-capacidad-juridica 1.00 → 0.00
- 38 documentos, 94 páginas, mixta-100: cambian iso, p-capacidad-juridica; recall@6 al modelo distinto en p-capacidad-juridica 1.00 → 0.00
