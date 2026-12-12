# Guía de anotación · v0 (S0-08)

Guía del piloto de anotación (EBI-73). Resume las reglas del PRD 1.6 §5 y §7.1. **Si esta guía y el PRD discrepan, manda el PRD**, y la discrepancia se anota como una regla ambigua en `eval/piloto/resultado.md`. Pasa a v1 en S2-11 con lo que enseñe el piloto.

## 1. Antes de empezar

- **Se anota a ciegas.** No se mira la salida de ningún modelo: ni el informe ni la muestra del spike S0-06, que usa las mismas páginas, ni ninguna preanotación. Tampoco se miran los informes de evaluación de las entidades. Cada anotador termina su anotación antes de abrir nada de eso.
- **Se anota en local.** Los documentos y las anotaciones viven en `$SECOPILOT_GOLD_DIR`, nunca en el repositorio, en la integración continua ni en servicios compartidos. Al repositorio solo llega el resultado agregado.
- **La carpeta `3-Evaluacion*/` no se usa.** Un sprint planning dirá en qué sprint se puede usar. Cuando se habilite, los informes de las entidades serán una referencia, no la verdad, porque traen errores de plantilla y veredictos contradictorios.
- **Se cronometra.** Cada anotador apunta por separado los minutos de extracción (§3 a §5) y los minutos de valoración del estado (§6).

## 2. Qué es un requisito

Un requisito es algo que el pliego exige al proponente. Se anota **todo** requisito del tramo (`eval/piloto/tramo.md`), con estas reglas:

- **Extracción fiel.** Se anota lo que el documento exige, no lo que suele exigirse. El texto literal manda sobre cualquier resumen.
- **Texto ajeno.** Las plantillas, los manuales y las obligaciones que no son del proponente no son requisitos.
- **Unidad.** Un requisito es una exigencia que se cumple o no como un todo. La experiencia es **un** requisito compuesto con subcondiciones (número de contratos, suma, códigos UNSPSC, antigüedad, objeto similar, umbral diferencial): no se parte en varios.
- **Especificaciones técnicas.** En el piloto se anotan todas las del tramo. El tope de 30 por proceso de §7.1 regla 7 aplica al gold set, no al piloto.

## 3. Tipo (PRD §5.1)

El tipo se decide por el **efecto**, aplicando la primera regla que se cumpla. El título del pliego no cuenta: los pliegos llaman «habilitante jurídico» a casi todo lo documental.

1. Otorga puntaje → `ponderable`.
2. Describe el bien o servicio a contratar → `especificacion`.
3. Exige acreditar una condición de la empresa o de su equipo → `habilitante`.
4. Exige entregar un documento sin acreditar con él una condición → `documento`.

## 4. Categoría

Una de las seis: `juridica`, `financiera`, `tecnica`, `experiencia`, `equipo` (equipo de trabajo) y `documental`. Si un requisito no cabe en ninguna, se anota la que más se acerque y se apunta en las reglas ambiguas: el piloto también comprueba que las seis categorías bastan (PRD §10).

**Equipo de trabajo**: perfiles exigidos con título, experiencia y certificaciones personales. Puede ser habilitante o ponderable. Si el pliego pide los soportes solo al adjudicatario, es «No valorable», con motivo compromiso de ejecución.

## 5. Subsanable (PRD §5.4)

`si`, `no` o `no_determinado`. Se toma del pliego. Si el pliego no lo dice, aplica la regla por defecto: lo que no otorga puntaje es subsanable. No son subsanables los documentos que acreditan puntaje o desempate, la garantía de seriedad ni la oferta económica.

## 6. Estado frente a la empresa (PRD §5.2 y §5.3)

Primero se fija la aplicabilidad:

- **Aplica**: se valora con un estado de cumplimiento.
- **No aplica**: se anota `No aplica` como estado.
- **No valorable**: se anota `No valorable: <motivo>`. Los motivos posibles son compromiso de ejecución, depende de la oferta, se elabora para la oferta, se obtiene para este proceso o se acepta con carta.
- **Ponderable**: en el MVP no se valora; se anota `Ponderable` como estado.

Si aplica, el estado de cumplimiento es uno de estos:

| Estado | Cuándo |
|---|---|
| `Cumple` | La evidencia, vigente y del titular correcto, acredita todo el requisito |
| `No cumple` | Hay evidencia y contradice el requisito, o un indicador está bajo el umbral |
| `Insuficiente` | Hay evidencia relacionada que no acredita del todo: vencida en la fecha de cierre, parcial o de otro titular |
| `Sin evidencia` | No hay nada pertinente entre los documentos de la empresa |
| `Incierto` | No se puede decidir: redacción ambigua, documentos que se contradicen, lectura deficiente, fuente faltante o un dato que falta. Entre `Cumple` e `Incierto`, se elige `Incierto` |

Reglas que deciden el estado:

- **Fecha de referencia**: la de cierre del proceso.
- **Condición y documento RUP van por separado.** El indicador financiero o la experiencia es un requisito (la condición). El RUP vigente y en firme es otro requisito (el documento).
  - **Con RUP en PDF**: la condición se valora con los datos del RUP y el documento con su existencia y vigencia.
  - **Sin RUP**: la condición se valora con balance y PyG, o con certificados de experiencia. El documento RUP queda `Sin evidencia`.
  - **Con las dos fuentes**: manda el RUP. Si el indicador calculado del mismo año no coincide, redondeado a los decimales del RUP, el estado es `Incierto`.
  - **RUP vencido o sin firmeza** en la fecha de cierre: el documento queda `Insuficiente` y la condición se valora sin RUP.
- **Año financiero**: el que pide el pliego. Si no consta o es de otro año, el estado es `Incierto`.
- **Experiencia**: se eligen, dentro del tope, los contratos elegibles de mayor valor. Si la suma no alcanza, el estado es `Insuficiente`. Si un contrato no tiene objeto, fecha o códigos confirmables, su subcondición es `Incierto`.
- **Quién firma**: si firma un revisor fiscal distinto del registrado, o un suplente sin autorización, el estado es `Insuficiente`. Si no se puede leer quién firma, `Incierto`.
- **Titular**: una evidencia de otra empresa no acredita. La de una persona solo acredita requisitos de equipo de trabajo.

## 7. Precedencia (PRD §5.5)

- Se anota el requisito **vigente**. Si existe el definitivo, el proyecto no produce requisitos.
- El pliego o su complemento manda sobre el estudio previo.
- Una adenda cargada produce requisitos como cualquier otro documento. Si choca con otro documento vigente, se anotan los dos y se apunta la contradicción.
- Si el pliego remite al cuestionario de SECOP II y este no está, se apunta «fuente faltante».

## 8. Formato de anotación

Cada anotador guarda un JSON en `$SECOPILOT_GOLD_DIR/piloto/anotador-a.json` o `anotador-b.json`:

```json
{
  "anotador": "A",
  "minutos_extraccion": 0,
  "minutos_estado": 0,
  "requisitos": [
    {
      "id": "A01",
      "pagina": 12,
      "texto": "texto literal tal como aparece en el pliego",
      "tipo": "habilitante",
      "categoria": "juridica",
      "subsanable": "si",
      "estado": "Cumple",
      "nota": "opcional: dudas o regla ambigua"
    }
  ]
}
```

- `id` es único dentro del archivo. Se usa el prefijo del anotador (`A01`, `B01`, …).
- `pagina` es la página del PDF (contando desde 1), no la numeración impresa.
- `texto` es el literal completo. Si el requisito cruza de página, se anota la página donde empieza.
- `estado` usa exactamente las etiquetas del §6.

Al terminar, un ingeniero ejecuta `python eval/piloto/acuerdo.py --salida eval/piloto/resultado.md`. El script empareja los requisitos de los dos anotadores (misma página y al menos la mitad del texto en común, uno a uno, PRD §7.2). Calcula el F1 de extracción, la kappa sobre los estados, el acuerdo en tipo, categoría y subsanable, los minutos y la proyección de horas. No escribe texto de los documentos.

Después, los dos anotadores resuelven juntos las discrepancias que lista el script, y la versión acordada queda en `$SECOPILOT_GOLD_DIR/piloto/gold.json`, con el mismo formato y `"anotador": "acordado"`. Las reglas que resultaron ambiguas se escriben al final de `resultado.md`.
