// Enrutado mínimo con la History API (design.md de interfaz-administracion, respuesta 2): sin enrutador.
import { useSyncExternalStore } from "react";

const CAMBIO = "secopilot:ruta";

export type Ruta =
  | { pantalla: "entrar" }
  | { pantalla: "licitaciones" }
  | { pantalla: "nueva-licitacion" }
  | { pantalla: "licitacion"; id: string }
  | { pantalla: "catalogo" }
  | { pantalla: "postulacion"; id: string }
  | { pantalla: "resultado"; id: string }
  | { pantalla: "desconocida" };

/** Traduce una ruta del navegador a la pantalla que le toca. */
export function resolver(ruta: string): Ruta {
  const limpia = ruta.length > 1 ? ruta.replace(/\/+$/, "") : ruta;
  if (limpia === "/entrar") return { pantalla: "entrar" };
  if (limpia === "/licitaciones") return { pantalla: "licitaciones" };
  if (limpia === "/licitaciones/nueva") return { pantalla: "nueva-licitacion" };
  if (limpia === "/catalogo") return { pantalla: "catalogo" };
  const resultado = /^\/postulaciones\/([^/]+)\/resultado$/.exec(limpia);
  if (resultado) return { pantalla: "resultado", id: decodeURIComponent(resultado[1]) };
  const postulacion = /^\/postulaciones\/([^/]+)$/.exec(limpia);
  if (postulacion) return { pantalla: "postulacion", id: decodeURIComponent(postulacion[1]) };
  const detalle = /^\/licitaciones\/([^/]+)$/.exec(limpia);
  if (detalle) return { pantalla: "licitacion", id: decodeURIComponent(detalle[1]) };
  return { pantalla: "desconocida" };
}

/** Cambia la ruta del navegador y avisa a la aplicación. */
export function navegar(ruta: string, { reemplazar = false } = {}): void {
  if (window.location.pathname === ruta) return;
  if (reemplazar) window.history.replaceState(null, "", ruta);
  else window.history.pushState(null, "", ruta);
  window.dispatchEvent(new Event(CAMBIO));
}

function suscribir(aviso: () => void): () => void {
  window.addEventListener("popstate", aviso);
  window.addEventListener(CAMBIO, aviso);
  return () => {
    window.removeEventListener("popstate", aviso);
    window.removeEventListener(CAMBIO, aviso);
  };
}

/** La ruta actual del navegador; vuelve a pintar al navegar o con atrás y adelante. */
export function useRuta(): string {
  return useSyncExternalStore(suscribir, () => window.location.pathname);
}
