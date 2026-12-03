# ADR-004 — Elección del frontend de SECOPilot

**Estado** aceptado para el MVP local · **Fecha de decisión** 2026-11-25

## Contexto

El usuario necesita seguir el proceso desde la carga de documentos hasta la revisión de los resultados. Durante la carga debe poder comprobar qué archivos se guardaron, cuáles se omitieron y de qué ZIP proviene cada documento. Durante el análisis, necesita consultar el estado de cada requisito, abrir la evidencia citada y registrar una revisión humana.

## Decisión

Usar **React con TypeScript y Vite** para la interfaz del MVP. React permite construir y coordinar componentes como un indicador de estado, una tabla de requisitos y un visor documental. TypeScript aporta tipos para los datos que la interfaz recibe de la API. Vite ejecuta el entorno de desarrollo y genera la compilación del frontend. [Estado compartido en React](https://react.dev/learn/sharing-state-between-components) · [TypeScript en React](https://react.dev/learn/typescript) · [Vite](https://vite.dev/guide/)

La ventaja para SECOPilot está en combinar esos componentes para que el usuario siga el proceso y entienda sus resultados. Durante una carga, la interfaz muestra el estado de la operación, el listado de documentos guardados, los avisos de archivos omitidos y el ZIP de origen. En la revisión documental, el flujo previsto permitirá filtrar los requisitos por estado, seleccionar una fila y mostrar al lado la página citada, conservando el filtro al pasar al siguiente requisito.

La integración de librerias como React-PDF, MUI Data Grid y TanStack Query son opciones para etapas posteriores. MUI Data Grid puede aportar filtros y selección de filas. TanStack Query puede consultar periódicamente los estados disponibles en la API. [React-PDF](https://github.com/wojtekmaj/react-pdf#usage) · [MUI Data Grid](https://mui.com/x/react-data-grid/) · [TanStack Query](https://tanstack.com/query/latest/docs/framework/react/reference/functions/useQuery)

## Alternativa evaluada

**Streamlit** permitía implementar con rapidez una interfaz de carga y consulta mediante formularios, tablas y un visor PDF. Se descartó para el frontend del MVP porque se priorizó el control sobre cómo se actualizan y sincronizan el estado del análisis, la selección de la matriz y el visor. Implementar esa coordinación en Streamlit requeriría gestionar el estado de sesión y las reejecuciones de la interfaz al interactuar con sus controles. [Flujo de ejecución de Streamlit](https://docs.streamlit.io/develop/api-reference/execution-flow) · [Estado de sesión](https://docs.streamlit.io/develop/api-reference/caching-and-state/st.session_state) · [Visor PDF](https://docs.streamlit.io/develop/api-reference/media/st.pdf)

## Consecuencias

El equipo mantiene un proyecto frontend separado y debe integrar y probar las interacciones entre sus componentes. Para mostrar el avance por etapa o por documento, la interfaz necesita recibir datos de estado con ese nivel de detalle.
