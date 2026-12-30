import { useEffect, useRef, useState, type FormEvent } from "react";

import type { CambiosFicha, Licitacion, ValorCorregible } from "../api/cliente";
import { fecha } from "../fechas";
import { aCampoBogota, conMiles, deCampoBogota, PRESUPUESTO_VALIDO } from "./valores";

/** El valor vigente; si lo puso el usuario, lo marca y deja el de SECOP II en el `title`. */
function Corregible({ valor, mostrar }: { valor: ValorCorregible<string>; mostrar: (v: string | null) => string }) {
  if (valor.usuario === null) return <dd>{mostrar(valor.efectivo)}</dd>;
  const sistema = valor.sistema === null ? "no informado" : mostrar(valor.sistema);
  return <dd title={`SECOP II: ${sistema}`}>{mostrar(valor.efectivo)} (corregido)</dd>;
}

/**
 * La ficha con sus siete datos; en un borrador, fecha de cierre y presupuesto se corrigen. `alCorregir` devuelve el
 * texto del error, `null` si se guardó o `undefined` si ya había un envío en curso.
 */
export function Ficha({
  licitacion,
  editable,
  alCorregir,
}: {
  licitacion: Licitacion;
  editable: boolean;
  alCorregir: (cambios: CambiosFicha) => Promise<string | null | undefined>;
}) {
  const { ficha, fecha_cierre, presupuesto_oficial } = licitacion;
  // Lo que había al abrir el formulario: solo se envía lo que cambie respecto a ello.
  const [inicial, setInicial] = useState<{ cierre: string; presupuesto: string } | null>(null);
  const [cierre, setCierre] = useState("");
  const [presupuesto, setPresupuesto] = useState("");
  const [error, setError] = useState<string | null>(null);
  const botonCorregir = useRef<HTMLButtonElement>(null);
  const formulario = useRef<HTMLFormElement>(null);
  const campoCierre = useRef<HTMLInputElement>(null);
  const devolverFoco = useRef(false);
  // Sube cada vez que se abre o se cierra: la respuesta de un formulario anterior no cierra el que hay ahora.
  const apertura = useRef(0);

  // En un efecto: al cerrar tras la respuesta, el botón aún no está pintado.
  useEffect(() => {
    if (inicial || !devolverFoco.current) return;
    devolverFoco.current = false;
    botonCorregir.current?.focus();
  }, [inicial]);

  function abrir() {
    apertura.current += 1;
    const valores = {
      cierre: aCampoBogota(fecha_cierre.efectivo),
      presupuesto: presupuesto_oficial.efectivo ?? "",
    };
    setInicial(valores);
    setCierre(valores.cierre);
    setPresupuesto(valores.presupuesto);
    setError(null);
  }

  function cerrar() {
    // Si mientras se guardaba se pasó a otro control, no se le quita el foco.
    const activo = document.activeElement;
    devolverFoco.current = activo === document.body || !!formulario.current?.contains(activo);
    apertura.current += 1;
    setInicial(null);
    setError(null);
  }

  async function guardar(evento: FormEvent) {
    evento.preventDefault();
    if (!inicial) return;
    // Una fecha a medio escribir llega como vacía: enviarla borraría la corrección.
    if (campoCierre.current?.validity.badInput) {
      setError("La fecha de cierre está incompleta: termínala o bórrala.");
      return;
    }
    const cambios: CambiosFicha = {};
    // Un campo vacío borra la corrección (`null`); si no la había, no hay nada que borrar.
    if (cierre !== inicial.cierre && (cierre !== "" || fecha_cierre.usuario !== null)) {
      cambios.fecha_cierre = cierre === "" ? null : deCampoBogota(cierre);
    }
    const nuevo = presupuesto.trim();
    if (nuevo !== inicial.presupuesto && (nuevo !== "" || presupuesto_oficial.usuario !== null)) {
      if (nuevo !== "" && !PRESUPUESTO_VALIDO.test(nuevo)) {
        setError("Escribe el presupuesto sin separadores de miles y con punto para los decimales.");
        return;
      }
      cambios.presupuesto_oficial = nuevo === "" ? null : nuevo;
    }
    if (Object.keys(cambios).length === 0) return cerrar();
    setError(null);
    const enviada = apertura.current;
    const fallo = await alCorregir(cambios);
    if (fallo === null) {
      if (apertura.current === enviada) cerrar();
    } else if (fallo !== undefined) setError(fallo);
  }

  return (
    <>
      <dl className="ficha" aria-label="Ficha">
        <dt>Nombre</dt>
        <dd>{ficha.nombre ?? "—"}</dd>
        <dt>Descripción</dt>
        <dd>{ficha.descripcion ?? "—"}</dd>
        <dt>Referencia</dt>
        <dd>{ficha.referencia ?? "—"}</dd>
        <dt>Entidad</dt>
        <dd>{ficha.entidad ?? "—"}</dd>
        <dt>Fase</dt>
        <dd>{ficha.fase ?? "—"}</dd>
        <dt>Fecha de cierre</dt>
        <Corregible valor={fecha_cierre} mostrar={fecha} />
        <dt>Presupuesto oficial</dt>
        <Corregible valor={presupuesto_oficial} mostrar={conMiles} />
      </dl>
      {editable && !inicial && (
        <button type="button" ref={botonCorregir} onClick={abrir}>
          Corregir ficha
        </button>
      )}
      {editable && inicial && (
        <form aria-label="Corregir ficha" ref={formulario} onSubmit={guardar} noValidate>
          <label>
            Fecha de cierre
            <input
              type="datetime-local"
              ref={campoCierre}
              autoFocus
              value={cierre}
              onChange={(e) => setCierre(e.target.value)}
            />
          </label>
          <label>
            Presupuesto oficial
            <input type="text" inputMode="decimal" value={presupuesto} onChange={(e) => setPresupuesto(e.target.value)} />
          </label>
          <p>La hora es la de Bogotá. Deja un campo vacío para volver al valor de SECOP II.</p>
          <button type="submit">Guardar</button>
          <button type="button" onClick={cerrar}>
            Cancelar
          </button>
        </form>
      )}
      {error && <p role="alert">{error}</p>}
    </>
  );
}
