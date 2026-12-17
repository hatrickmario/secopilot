// Raíz de la interfaz: la sesión decide qué se ve (FR-33, ADR-008 §3.8). Sin sesión, toda ruta lleva a /entrar;
// tras iniciarla, administración va a /licitaciones y empresa a /catalogo, y un perfil que abre una ruta del otro
// vuelve a su inicio (design.md de interfaz-administracion, respuesta 7).
import { useEffect, useState } from "react";

import { alPerderSesion, cerrarSesion, sesionActual, type Cuenta, type Perfil } from "./api/cliente";
import { navegar, resolver, useRuta, type Ruta } from "./rutas";
import { Catalogo } from "./pantallas/Catalogo";
import { DetalleLicitacion } from "./pantallas/DetalleLicitacion";
import { Entrar } from "./pantallas/Entrar";
import { Licitaciones } from "./pantallas/Licitaciones";
import { NuevaLicitacion } from "./pantallas/NuevaLicitacion";
import { Postulacion } from "./pantallas/Postulacion";
import { ResultadoPostulacion } from "./pantallas/ResultadoPostulacion";

const INICIO: Record<Perfil, string> = { administracion: "/licitaciones", empresa: "/catalogo" };

const PANTALLAS_DE: Record<Perfil, Ruta["pantalla"][]> = {
  administracion: ["licitaciones", "nueva-licitacion", "licitacion"],
  empresa: ["catalogo", "postulacion", "resultado"],
};

type EstadoSesion = { tipo: "comprobando" } | { tipo: "sin-sesion" } | { tipo: "con-sesion"; cuenta: Cuenta };

export function Aplicacion() {
  const camino = useRuta();
  const ruta = resolver(camino);
  const [sesion, setSesion] = useState<EstadoSesion>({ tipo: "comprobando" });

  useEffect(() => {
    let vigente = true;
    sesionActual()
      .then((cuenta) => vigente && setSesion(cuenta ? { tipo: "con-sesion", cuenta } : { tipo: "sin-sesion" }))
      .catch(() => vigente && setSesion({ tipo: "sin-sesion" }));
    const quitar = alPerderSesion(() => setSesion({ tipo: "sin-sesion" }));
    return () => {
      vigente = false;
      quitar();
    };
  }, []);

  const destino =
    sesion.tipo === "sin-sesion"
      ? ruta.pantalla === "entrar"
        ? null
        : "/entrar"
      : sesion.tipo === "con-sesion" && !PANTALLAS_DE[sesion.cuenta.perfil].includes(ruta.pantalla)
        ? INICIO[sesion.cuenta.perfil]
        : null;

  useEffect(() => {
    if (destino) navegar(destino, { reemplazar: true });
  }, [destino]);

  if (sesion.tipo === "comprobando") return <p>Cargando…</p>;
  if (sesion.tipo === "sin-sesion") {
    if (ruta.pantalla !== "entrar") return null;
    return (
      <Entrar
        alEntrar={(cuenta) => {
          setSesion({ tipo: "con-sesion", cuenta });
          navegar(INICIO[cuenta.perfil], { reemplazar: true });
        }}
      />
    );
  }
  if (destino) return null;

  async function salir() {
    try {
      await cerrarSesion();
    } finally {
      setSesion({ tipo: "sin-sesion" });
      navegar("/entrar", { reemplazar: true });
    }
  }

  return (
    <>
      <header className="cabecera">
        <strong>SECOPilot</strong>
        <span>{sesion.cuenta.usuario}</span>
        <button type="button" onClick={salir}>
          Cerrar sesión
        </button>
      </header>
      {ruta.pantalla === "licitaciones" && <Licitaciones />}
      {ruta.pantalla === "nueva-licitacion" && <NuevaLicitacion />}
      {ruta.pantalla === "licitacion" && <DetalleLicitacion key={ruta.id} id={ruta.id} />}
      {ruta.pantalla === "catalogo" && <Catalogo />}
      {ruta.pantalla === "postulacion" && <Postulacion key={ruta.id} id={ruta.id} />}
      {ruta.pantalla === "resultado" && <ResultadoPostulacion key={ruta.id} id={ruta.id} />}
    </>
  );
}
