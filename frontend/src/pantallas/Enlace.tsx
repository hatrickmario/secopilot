import type { MouseEvent, ReactNode } from "react";

import { navegar } from "../rutas";

/** Enlace interno: cambia de pantalla sin recargar la página. */
export function Enlace({ a, children }: { a: string; children: ReactNode }) {
  function seguir(evento: MouseEvent<HTMLAnchorElement>) {
    if (evento.button !== 0 || evento.metaKey || evento.ctrlKey || evento.shiftKey || evento.altKey) return;
    evento.preventDefault();
    navegar(a);
  }
  return (
    <a href={a} onClick={seguir}>
      {children}
    </a>
  );
}
