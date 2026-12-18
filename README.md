# SECOPilot

> **Documento vivo.** Se actualiza al cerrar cada sprint, en el paso 5 de `/sprint-close` («Documentos vivos», [ADR-007 §7.3](docs/adr/ADR-007-agentic-software-factory.md)). No inventa nada: resume y enlaza los documentos del repositorio y de Linear. Lo que todavía no tiene fuente dice **«En construcción»**.
>
> **Última actualización:** cierre del Sprint 0 (2026-12-15).

## Contenido

1. [Descripción general del proyecto](#1-descripción-general-del-proyecto)
2. [Arquitectura del sistema](#2-arquitectura-del-sistema)
3. [Modelo de datos](#3-modelo-de-datos)
4. [Especificación de la API](#4-especificación-de-la-api)
5. [Alcance](#5-alcance)
6. [Mapa de la documentación](#6-mapa-de-la-documentación)

## 1. Descripción general del proyecto

Fuente: [PRD 1.6 §1 y §2](docs/PRD_SECOPilot.md) y el [flujo de licitaciones](docs/workflows/tender-management.md).

SECOPilot recibe los documentos de un proceso de contratación pública de SECOP II (Colombia) y los documentos de una empresa. Extrae los requisitos del proceso, los contrasta con las evidencias de la empresa y da a cada requisito un estado explicado y citado. Muestra las brechas y una recomendación de participación derivada por reglas. La persona revisa, corrige y decide.

- **Usuario:** quien decide o prepara la participación de una empresa de tecnología. El trabajo principal es decidir pronto si vale la pena participar, con la lista de brechas como salida.
- **Dos perfiles:**
  - **Administración** busca la licitación por su código en SECOP II, adjunta los pliegos, revisa los requisitos extraídos y publica la licitación.
  - **Empresa** gestiona su repositorio privado de documentos, se postula a una licitación publicada, asocia evidencias a cada requisito y consulta el análisis de brechas.
- **Hipótesis que el MVP debe responder** (PRD §1):
  - H1: extracción de requisitos sin inventarlos.
  - H2: estado por requisito, casi sin falsos «Cumple».
  - H3: citas que sustentan la conclusión.
  - H4: abstención cuando el sistema no sabe.
  - H5: coste de revisar frente a analizar desde cero.
- **Datos:**
  - Al repositorio, a las pruebas, a la CI y a las demostraciones solo llegan documentos públicos y sintéticos (prefijo `SINT-`).
  - El gold set tiene documentos reales con datos personales. Vive solo en local, en `SECOPILOT_GOLD_DIR`, fuera del repositorio ([PRD §7.1](docs/PRD_SECOPilot.md), [plan del gold set](eval/gold/plan.md)).
- **Contexto:** TFM con entrega el 5 de enero de 2027, desarrollado por dos ingenieros con asistentes de IA. El código lo implementa una factory de agentes con barreras de calidad y aprobación humana ([ADR-007](docs/adr/ADR-007-agentic-software-factory.md)).

**Estado actual:**
- El Sprint 0 (preparación) está cerrado y pasó la puerta de salida: [S0-review](backlog/sprints/S0-review.md) e [informe](backlog/sprints/S0-report.md).
- El Sprint 1 (14 a 18 de diciembre) entregó el flujo mínimo de punta a punta: administración crea el borrador desde SECOP II, adjunta el pliego, se extraen y validan los requisitos y se publica; una empresa abre su postulación, asocia evidencias y recibe el estado citado de dos requisitos. Cierre en [S1-review](backlog/sprints/S1-review.md) e [informe](backlog/sprints/S1-report.md).
- Interfaz mínima en `frontend/` (React y Vite) y harness v0 (`make eval`) para medir la extracción y la validación.

**Puesta en marcha:** [backend/README.md](backend/README.md) (`make setup`, `make test`, `make up`).

### Arrancar en local

No hay ningún despliegue público: la aplicación corre en la máquina de cada ingeniero. Desde la raíz, con Docker, `uv`
0.13.12 y Node 22, y `.env` copiado de `.env.example`:

```bash
make setup                      # dependencias y hooks
make up                         # MariaDB, Versity S3 y Qdrant
cd backend && set -a && source ../.env && set +a   # en cada terminal: la API y el worker leen .env de la raíz
uv run --locked alembic upgrade head
cd .. && make cuentas && cd backend                # admin, SINT-A y SINT-B
uv run --locked uvicorn --factory secopilot.api.app:crear_app --host 127.0.0.1 --port 8000   # terminal 1
uv run --locked python -m secopilot.trabajos.worker                                         # terminal 2
cd frontend && npm ci && npm run dev                                                         # terminal 3, desde la raíz
```

- **Web:** <http://127.0.0.1:5173>. La API está en <http://127.0.0.1:8000/api/v1> (esquema en `/api/v1/openapi.json`).
- **Cuentas:** `admin` (administración), `SINT-A` y `SINT-B` (empresas). Las claves son `SECOPILOT_CLAVE_ADMIN`,
  `SECOPILOT_CLAVE_SINT_A` y `SECOPILOT_CLAVE_SINT_B` de tu `.env`.
- **Modelo y SECOP II:** con las variables por defecto se llama a SECOP II y a Claude Haiku 5.5 de verdad
  (`ANTHROPIC_API_KEY` en `.env`). Para una demo sin coste, arranca la API y el worker con
  `SECOPILOT_CLIENTE_MODELO=reproducir SECOPILOT_CLIENTE_SECOP=reproducir`: solo responden el proceso grabado
  `CO1.NTC.10633812` y los PDF `SINT-` de `backend/tests/fabricas/`.
- **Dónde se cargan los datos:** como `admin`, en «Nueva licitación» con el código de SECOP II y después adjuntando el
  pliego en PDF. Como empresa, los certificados van al repositorio de la empresa o como evidencia de un requisito en su
  postulación. En el Sprint 1 solo se leen PDF con texto; ZIP, DOCX, XLSX y OCR llegan en el Sprint 2.

## 2. Arquitectura del sistema

Fuentes:
- Monolito y procesos: [ADR-008 §2](docs/adr/ADR-008-backend-api.md).
- Almacenamiento: [ADR-001](docs/adr/ADR-001-object-storage.md), [ADR-002](docs/adr/ADR-002-seleccion-bd-relacional.md) y [ADR-003](docs/adr/ADR-003-seleccion-setup-rag.md).
- Interfaz: [ADR-004](docs/adr/ADR-004-frontend.md).
- Lectura de documentos: [ADR-005](docs/adr/ADR-005-document-readers.md) y [ADR-006](docs/adr/ADR-006-ocr-engine-selection.md).
- Observabilidad: [ADR-009](docs/adr/ADR-009-observabilidad-opentelemetry.md).
- Modelo de extracción: [spike S0-06](docs/spikes/extraccion.md).
- Consulta a SECOP II: [spike S0-07](docs/spikes/secop-ficha.md).
- Servicios: [`compose.yml`](compose.yml).

### C4 nivel 1: contexto

```mermaid
C4Context
    title SECOPilot: contexto del sistema
    Person(admin, "Administración", "Prepara y publica licitaciones")
    Person(empresa, "Empresa", "Gestiona su repositorio y sus postulaciones")
    System(secopilot, "SECOPilot", "Extrae requisitos, los contrasta con las evidencias y explica cada estado con citas")
    System_Ext(secop, "SECOP II (datos.gov.co)", "API SODA, conjunto p6dx-8zbt: ficha del proceso por código")
    System_Ext(anthropic, "API de Anthropic", "Claude Haiku 5.5: extracción, validación y valoración")
    Rel(admin, secopilot, "Crea el borrador, adjunta pliegos, revisa y publica")
    Rel(empresa, secopilot, "Carga documentos, se postula y consulta brechas")
    Rel(secopilot, secop, "Consulta la ficha", "HTTPS")
    Rel(secopilot, anthropic, "Llama al modelo", "HTTPS")
```

### C4 nivel 2: contenedores

```mermaid
C4Container
    title SECOPilot: contenedores del MVP local
    Person(usuario, "Administración o empresa")
    System_Ext(secop, "SECOP II (datos.gov.co)")
    System_Ext(anthropic, "API de Anthropic", "Claude Haiku 5.5")
    System_Boundary(sp, "SECOPilot") {
        Container(fe, "Frontend", "React, TypeScript, Vite", "Interfaz de los dos perfiles (ADR-004)")
        Container(api, "API", "Python 3.12, FastAPI", "REST/JSON en /api/v1; valida, persiste, encola y responde (ADR-008)")
        Container(worker, "Worker", "Python 3.12", "Ejecuta la cola: lectura, OCR con PaddleOCR-VL, clasificación, extracción, validación, indexación, valoración y resumen (ADR-005, ADR-006, ADR-008)")
        Container(harness, "Harness de evaluación", "Python", "Mide H1 a H5 por la misma API (ADR-008)")
        ContainerDb(db, "MariaDB 12.3", "Base relacional", "Datos de producto, cuentas, sesiones y cola de trabajos (ADR-002)")
        ContainerDb(qdrant, "Qdrant 1.20.2", "Base vectorial", "Fragmentos de los documentos de la empresa; bge-m3 y BM25 (ADR-003)")
        ContainerDb(s3, "Versity S3 Gateway 1.11.0", "Almacenamiento de objetos", "Documentos originales (ADR-001)")
        Container(mlflow, "MLflow 3.18.1", "Perfil observabilidad", "Trazas OpenTelemetry (ADR-009)")
    }
    Rel(usuario, fe, "Usa", "HTTPS")
    Rel(fe, api, "Sesión con cookie y JSON", "/api/v1")
    Rel(harness, api, "Misma API")
    Rel(api, db, "SQLAlchemy y PyMySQL")
    Rel(api, s3, "boto3")
    Rel(api, secop, "Ficha por código")
    Rel(worker, db, "Reclama trabajos", "SKIP LOCKED")
    Rel(worker, s3, "boto3")
    Rel(worker, qdrant, "Indexa y recupera")
    Rel(worker, anthropic, "Hasta 4 llamadas concurrentes")
    Rel(api, mlflow, "OTel")
    Rel(worker, mlflow, "OTel")
```

### C4 nivel 3: componentes

Paquetes del backend de [ADR-008 §3.15](docs/adr/ADR-008-backend-api.md) y [`.factory/profile.yaml`](.factory/profile.yaml). Cada flecha es una importación permitida; import-linter (`make estatico`) rechaza las demás.

```mermaid
flowchart TB
    api["api · rutas FastAPI y sesión"]
    trabajos["trabajos · cola y worker"]
    harness["harness · make eval, por HTTP"]
    servicios["servicios · casos de uso y puertos"]
    contrato["contrato · esquemas de la API"]
    persistencia["persistencia · MariaDB, S3 y Qdrant"]
    ia["ia · cliente del modelo, embeddings y reordenador"]
    lectores["lectores · PDF con localizador"]
    dominio["dominio · reglas sin E/S"]
    api --> servicios
    api --> contrato
    trabajos --> servicios
    harness --> contrato
    servicios --> contrato
    servicios --> persistencia
    servicios --> ia
    servicios --> lectores
    contrato --> dominio
    persistencia --> dominio
    ia --> dominio
    lectores --> dominio
```

`api` no importa `persistencia`, `ia`, `lectores` ni `trabajos`; `harness` solo importa `contrato`. El frontend (`frontend/`) habla solo con la API.

## 3. Modelo de datos

Fuentes:
- Entidades: [PRD §5.7](docs/PRD_SECOPilot.md).
- Propiedad de los datos: [ADR-008 §3.4](docs/adr/ADR-008-backend-api.md).
- Cola de trabajos: [ADR-008 §3.7](docs/adr/ADR-008-backend-api.md).
- Cuentas y sesiones: [ADR-008 §3.8](docs/adr/ADR-008-backend-api.md).
- Colección vectorial: [ADR-003 §2](docs/adr/ADR-003-seleccion-setup-rag.md).
- Claves en S3: [ADR-008 §3.4](docs/adr/ADR-008-backend-api.md).

**En construcción:**
- Todavía no hay migraciones de Alembic ([backend/alembic](backend/alembic/README.md)).
- Solo `cuentas`, `sesiones` y `trabajos` tienen nombre de tabla fijado en un ADR. Las demás cajas son las entidades del PRD §5.7, y su nombre de tabla se fija con la migración que las cree.

```mermaid
flowchart LR
    subgraph MDB["MariaDB 12.3"]
        direction TB
        subgraph PLAT["Plataforma, sin owner_id"]
            cuentas["cuentas"] --> sesiones["sesiones"]
        end
        subgraph ADM["Producto de administración: owner_id = OWNER_ADMINISTRACION"]
            lic["Licitación"] --> docp["Documento del proceso"]
            docp --> req["Requisito"]
        end
        subgraph EMP["Producto de cada empresa: owner_id = empresa_id"]
            doce["Documento de la empresa"]
            perfil["Dato estructurado del perfil"]
            exp["Contrato de experiencia"]
            post["Postulación"] --> vinc["Vínculo requisito-evidencia"]
            post --> val["Valoración"]
        end
        trabajos[["trabajos (cola)"]]
    end
    subgraph QD["Qdrant 1.20.2"]
        frag[("Colección de fragmentos<br/>payload: owner_id, owner_type, level, doc_id")]
    end
    subgraph S3["Versity S3"]
        p1[/"administracion/licitaciones/{licitacion_id}/"/]
        p2[/"empresas/{owner_id}/"/]
    end
    MLF[("MLflow: trazas")]

    cuentas -. "empresa_id" .-> EMP
    post -- "una por empresa y licitación publicada" --> lic
    vinc --> req
    vinc --> doce
    val --> req
    doce --> perfil
    doce --> exp
    docp -. "archivo original" .-> p1
    doce -. "archivo original" .-> p2
    doce -. "indexación" .-> frag
    trabajos -. "ámbitos: licitacion, repositorio, postulacion" .-> ADM
    trabajos -.-> EMP
```

**Conexiones:**

| Almacén | Quién lo usa | Cliente | Aislamiento |
|---|---|---|---|
| MariaDB | API y worker | SQLAlchemy 2.1 y PyMySQL (`mariadb+pymysql://`) | `tipo_propietario` y `owner_id` en cada tabla de producto. Los repositorios exigen `owner_id` |
| Qdrant | Worker | Cliente de Qdrant | Filtro por `owner_type` y `owner_id`. Solo se indexan los documentos de la empresa |
| Versity S3 | API y worker | `boto3` | Prefijo por propietario |
| MLflow | API y worker | OpenTelemetry | Perfil `observabilidad` de `compose.yml` |

## 4. Especificación de la API

Fuentes:
- Contrato vigente: [`backend/openapi.json`](backend/openapi.json), OpenAPI 3.1, generado desde `secopilot.contrato`.
- Diseño de los recursos: [ADR-008 §3.5](docs/adr/ADR-008-backend-api.md).
- Sesión: [ADR-008 §3.8](docs/adr/ADR-008-backend-api.md).

**Implementado** (contrato vigente):

| Método | Ruta | Perfil | Respuesta |
|---|---|---|---|
| `GET` | `/api/v1/salud` | publico | `{"estado": "ok"}` |

**Diseñado en ADR-008 §3.5, en construcción.** Cada recurso entra al contrato con la historia que lo implementa:

| Recurso | Perfil |
|---|---|
| `/sesion` | `POST` publico; el resto, cualquiera |
| `/secop/procesos` | administracion |
| `/licitaciones`, `/licitaciones/{l}` y `/licitaciones/{l}/publicar` | administracion; empresa solo lee publicadas |
| `/licitaciones/{l}/documentos` y `/licitaciones/{l}/requisitos` | administracion; empresa solo lee publicadas |
| `/licitaciones/{l}/avance` y reintentos | administracion |
| `/repositorio/documentos` y reintentos | empresa |
| `/postulaciones` y `/postulaciones/{p}`, con `evidencias`, `confirmar`, `ejecuciones`, `avance`, `resultados` y `resumen` | empresa |

Convenciones (ADR-008 §3.1, §3.5 y §3.6):
- Rutas en español, en `kebab-case`.
- Errores RFC 9457 (`application/problem+json`).
- Paginación con `limite` y `desplazamiento`.
- Solo cambios aditivos dentro de `/api/v1`.
- La documentación interactiva está en `/api/v1/docs`, solo con `SECOPILOT_ENTORNO=desarrollo`.

## 5. Alcance

Fuentes:
- Features: issues padre del proyecto SECOPilot en Linear, equipo Ebis, por milestone.
- Prioridad y orden de recorte: [PRD §10](docs/PRD_SECOPilot.md).
- Estados a 2026-12-15.

### Sprint 0: preparación

| Feature | Issues | Estado |
|---|---|---|
| [EBI-6 · Factory y entorno reproducible](https://linear.app/ebis-lab/issue/EBI-6) | S0-01, S0-02, S0-03 (con S0-boot) | Done |
| [EBI-7 · Spikes de viabilidad](https://linear.app/ebis-lab/issue/EBI-7) | S0-04, S0-05, S0-06, S0-07 | Done |
| [EBI-8 · Piloto de anotación](https://linear.app/ebis-lab/issue/EBI-8) | S0-08 | Done |
| [EBI-9 · Decisiones y acuerdos de trabajo](https://linear.app/ebis-lab/issue/EBI-9) | S0-09, S0-10, S0-11, S0-13, S0-14 | Done |
| [EBI-10 · Ciclo del sprint](https://linear.app/ebis-lab/issue/EBI-10) | S0-12 (cierre) | Done al fusionar el PR de cierre |

### Sprint 1

| Feature | Issues | Estado |
|---|---|---|
| [EBI-11 · Ciclo del sprint](https://linear.app/ebis-lab/issue/EBI-11) | S1-01, S1-15 | Backlog |
| [EBI-12 · Acceso y licitación en borrador](https://linear.app/ebis-lab/issue/EBI-12) | S1-02, S1-03, S1-04, S1-05 | Historias en Done; la Feature se cierra con el close |
| [EBI-13 · Requisitos del borrador y publicación](https://linear.app/ebis-lab/issue/EBI-13) | S1-06, S1-07, S1-08 | Historias en Done; la Feature se cierra con el close |
| [EBI-14 · Postulación y análisis mínimos](https://linear.app/ebis-lab/issue/EBI-14) | S1-09, S1-10, S1-11 | Historias en Done; la Feature se cierra con el close |
| [EBI-15 · Ejecución e interfaz](https://linear.app/ebis-lab/issue/EBI-15) | S1-12, S1-13, S1-16 | Historias en Done; la Feature se cierra con el close |
| [EBI-16 · Medición](https://linear.app/ebis-lab/issue/EBI-16) | S1-14 | Done |

### Sprint 2

| Feature | Issues | Estado |
|---|---|---|
| [EBI-17 · Ciclo del sprint](https://linear.app/ebis-lab/issue/EBI-17) | S2-01, S2-12 | Backlog |
| [EBI-18 · Ingesta completa](https://linear.app/ebis-lab/issue/EBI-18) | S2-02, S2-03, S2-04, S2-08 | Backlog |
| [EBI-19 · Clasificación, precedencia y ficha](https://linear.app/ebis-lab/issue/EBI-19) | S2-05, S2-06, S2-07 | Backlog |
| [EBI-20 · Detalle de la licitación](https://linear.app/ebis-lab/issue/EBI-20) | S2-09 | Backlog |
| [EBI-21 · Medición](https://linear.app/ebis-lab/issue/EBI-21) | S2-10 | Backlog |
| [EBI-22 · Gold set](https://linear.app/ebis-lab/issue/EBI-22) | S2-11 | Backlog |

### Sprints 3 a 8 y nice-to-have

**En construcción.** Estos milestones ya tienen issues en Linear, pero todavía no tienen Features (issues padre). Se agrupan cuando se detalle cada sprint.

## 6. Mapa de la documentación

| Tema | Documento |
|---|---|
| Producto | [PRD 1.6](docs/PRD_SECOPilot.md) · [Flujo de licitaciones](docs/workflows/tender-management.md) |
| Decisiones de arquitectura | [ADR-001 a ADR-009](docs/adr/) · [Decisiones del Sprint 0](docs/adr/decisiones-sprint-0.md) |
| Proceso | [Definición de listo y de hecho](docs/proceso/dor-dod.md) · [ADR-007, factory de agentes](docs/adr/ADR-007-agentic-software-factory.md) · [Informes de sprint](backlog/sprints/) |
| Spikes del Sprint 0 | [docs/spikes](docs/spikes/README.md) |
| Evaluación | [Guía de anotación](eval/guia-anotacion.md) · [Plan del gold set](eval/gold/plan.md) · [Resultado del piloto](eval/piloto/resultado.md) |
| Backend y frontend | [backend/README.md](backend/README.md) · [frontend/README.md](frontend/README.md) |
| Especificaciones | [openspec/](openspec/) |
