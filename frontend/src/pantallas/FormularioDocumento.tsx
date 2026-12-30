import { useState, type FormEvent, type ReactNode } from "react";

import type { CambiosDocumento, Documento } from "../api/cliente";
import { etiqueta } from "../etiquetas";

const ROLES = ["pliego", "anexo_tecnico", "formato", "estudio_previo", "adenda", "cuestionario", "otro"];
const VERSIONES = ["proyecto", "definitivo", "unica"];
const VIGENCIAS = ["vigente", "sustituido"]; // `retirado` solo lo deja «Retirar»
const CATEGORIAS = ["juridica", "financiera", "tecnica", "experiencia", "equipo_de_trabajo", "documental"];

type Simple = "rol" | "version" | "vigencia";
type Campo = Simple | "categorias";

const mismas = (a: string[], b: string[]) => a.length === b.length && a.every((x) => b.includes(x));

/**
 * Corrección de la clasificación: envía solo los campos cambiados. «Usar el valor del sistema» envía `null` en los que
 * tenían un valor del usuario.
 */
export function FormularioDocumento({
  documento,
  alGuardar,
  alCancelar,
  children,
}: {
  documento: Documento;
  alGuardar: (cambios: CambiosDocumento) => void;
  alCancelar: () => void;
  children: ReactNode;
}) {
  // Lo que había al abrir: una relectura en segundo plano no convierte en cambios lo que no se tocó.
  const [inicial] = useState(documento);
  const [simples, setSimples] = useState<Record<Simple, string>>({
    rol: documento.rol?.efectivo ?? "",
    version: documento.version?.efectivo ?? "",
    vigencia: documento.vigencia?.efectivo ?? "",
  });
  const [categorias, setCategorias] = useState<string[]>(documento.categorias?.efectivo ?? []);
  const [delSistema, setDelSistema] = useState<ReadonlySet<Campo>>(new Set());

  const marcar = (campo: Campo, usar: boolean) =>
    setDelSistema((actuales) => {
      const nuevos = new Set(actuales);
      if (usar) nuevos.add(campo);
      else nuevos.delete(campo);
      return nuevos;
    });

  // Guardar un documento sin clasificar confirma su rol aunque sea el que puso el sistema: sin un rol del usuario no
  // sale de ese estado.
  const confirmaElRol = (campo: Simple) =>
    campo === "rol" && inicial.estado === "sin_clasificar" && !inicial.rol?.usuario && simples.rol !== "";

  function guardar(evento: FormEvent) {
    evento.preventDefault();
    const cambios: CambiosDocumento = {};
    for (const campo of ["rol", "version", "vigencia"] as const) {
      if (delSistema.has(campo)) {
        if (inicial[campo] && inicial[campo].usuario !== null) cambios[campo] = null;
      } else if (simples[campo] !== (inicial[campo]?.efectivo ?? "") || confirmaElRol(campo)) {
        cambios[campo] = simples[campo];
      }
    }
    if (delSistema.has("categorias")) {
      if (inicial.categorias && inicial.categorias.usuario !== null) cambios.categorias = null;
    } else if (!mismas(categorias, inicial.categorias?.efectivo ?? [])) {
      cambios.categorias = categorias;
    }
    if (Object.keys(cambios).length === 0) alCancelar();
    else alGuardar(cambios);
  }

  const usarSistema = (campo: Campo) => (
    <button
      type="button"
      onClick={() => {
        marcar(campo, true);
        if (campo === "categorias") setCategorias(inicial.categorias?.sistema ?? []);
        else setSimples((s) => ({ ...s, [campo]: inicial[campo]?.sistema ?? "" }));
      }}
    >
      Usar el valor del sistema
    </button>
  );

  const selector = (campo: Simple, titulo: string, opciones: string[], autoFocus = false) => (
    <div>
      <label>
        {titulo}
        <select
          autoFocus={autoFocus}
          value={simples[campo]}
          onChange={(e) => {
            marcar(campo, false);
            setSimples((s) => ({ ...s, [campo]: e.target.value }));
          }}
        >
          {/* Sin valor no se puede elegir «ninguno»: para quitarlo está «Usar el valor del sistema». */}
          {(!inicial[campo]?.efectivo || simples[campo] === "") && (
            <option value="" disabled>
              —
            </option>
          )}
          {opciones.map((o) => (
            <option key={o} value={o}>
              {etiqueta(o)}
            </option>
          ))}
        </select>
      </label>
      {usarSistema(campo)}
    </div>
  );

  return (
    <form aria-label="Corregir documento" className="correccion" onSubmit={guardar}>
      {selector("rol", "Rol", ROLES, true)}
      {selector("version", "Versión", VERSIONES)}
      {selector("vigencia", "Vigencia", VIGENCIAS)}
      <div>
        <fieldset>
          <legend>Categorías</legend>
          {CATEGORIAS.map((categoria) => (
            <label key={categoria}>
              <input
                type="checkbox"
                checked={categorias.includes(categoria)}
                onChange={(e) => {
                  marcar("categorias", false);
                  setCategorias((actuales) =>
                    e.target.checked ? [...actuales, categoria] : actuales.filter((c) => c !== categoria),
                  );
                }}
              />{" "}
              {etiqueta(categoria)}
            </label>
          ))}
        </fieldset>
        {usarSistema("categorias")}
      </div>
      {children}
      <button type="submit">Guardar</button>
      <button type="button" onClick={alCancelar}>
        Cancelar
      </button>
    </form>
  );
}
