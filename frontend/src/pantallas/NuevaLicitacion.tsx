import { useState, type FormEvent } from "react";

import { buscarFichas, crearLicitacion, ErrorApi, type Ficha } from "../api/cliente";
import { fecha } from "../fechas";
import { navegar } from "../rutas";

function mensajeBusqueda(error: unknown): string {
  if (error instanceof ErrorApi && error.status === 404) return "SECOP II no tiene ningún proceso con ese código.";
  if (error instanceof ErrorApi && error.status === 502) return "SECOP II no responde. Inténtalo de nuevo más tarde.";
  return "No se pudo consultar SECOP II.";
}

export function NuevaLicitacion() {
  const [codigo, setCodigo] = useState("");
  const [fichas, setFichas] = useState<Ficha[] | null>(null);
  const [elegida, setElegida] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState(false);

  async function buscar(evento: FormEvent) {
    evento.preventDefault();
    setOcupado(true);
    setError(null);
    setFichas(null);
    setElegida(null);
    try {
      const respuesta = await buscarFichas(codigo.trim());
      setFichas(respuesta.fichas);
      if (respuesta.fichas.length === 1) setElegida(respuesta.fichas[0].url);
    } catch (e) {
      setError(mensajeBusqueda(e));
    } finally {
      setOcupado(false);
    }
  }

  async function crear() {
    if (!elegida) return;
    setOcupado(true);
    setError(null);
    try {
      const licitacion = await crearLicitacion(codigo.trim(), elegida);
      navegar(`/licitaciones/${licitacion.id}`);
    } catch (e) {
      setError(e instanceof ErrorApi ? e.message : "No se pudo crear el borrador.");
      setOcupado(false);
    }
  }

  return (
    <main>
      <h1>Nueva licitación</h1>
      <form onSubmit={buscar}>
        <label>
          Código del proceso
          <input value={codigo} onChange={(e) => setCodigo(e.target.value)} placeholder="CO1.NTC.0000000" required />
        </label>
        <button type="submit" disabled={ocupado}>
          Buscar en SECOP II
        </button>
      </form>
      {error && <p role="alert">{error}</p>}
      {fichas && fichas.length === 0 && <p>SECOP II no devolvió ninguna ficha para ese código.</p>}
      {fichas && fichas.length > 0 && (
        <>
          <fieldset role="radiogroup" aria-label="Fichas del proceso">
            <legend>Elige la ficha del proceso</legend>
            {fichas.map((f) => (
              <label key={f.url} className="ficha">
                <input
                  type="radio"
                  name="ficha"
                  value={f.url}
                  checked={elegida === f.url}
                  onChange={() => setElegida(f.url)}
                />
                {`${f.nombre ?? f.codigo} · ${f.entidad ?? "entidad sin informar"} · cierre ${fecha(f.fecha_cierre)}`}
              </label>
            ))}
          </fieldset>
          <button type="button" onClick={crear} disabled={!elegida || ocupado}>
            Crear borrador
          </button>
        </>
      )}
    </main>
  );
}
