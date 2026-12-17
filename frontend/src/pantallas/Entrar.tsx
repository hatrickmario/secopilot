import { useState, type FormEvent } from "react";

import { ErrorApi, iniciarSesion, type Cuenta } from "../api/cliente";

export function Entrar({ alEntrar }: { alEntrar: (cuenta: Cuenta) => void }) {
  const [usuario, setUsuario] = useState("");
  const [clave, setClave] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);

  async function enviar(evento: FormEvent) {
    evento.preventDefault();
    setEnviando(true);
    setError(null);
    try {
      alEntrar(await iniciarSesion(usuario, clave));
    } catch (e) {
      setError(e instanceof ErrorApi && e.status === 401 ? "Usuario o clave no válidos." : "No se pudo iniciar sesión.");
    } finally {
      setEnviando(false);
    }
  }

  return (
    <main className="entrar">
      <h1>Iniciar sesión</h1>
      <form onSubmit={enviar}>
        <label>
          Usuario
          <input value={usuario} onChange={(e) => setUsuario(e.target.value)} autoComplete="username" required />
        </label>
        <label>
          Clave
          <input
            type="password"
            value={clave}
            onChange={(e) => setClave(e.target.value)}
            autoComplete="current-password"
            required
          />
        </label>
        {error && <p role="alert">{error}</p>}
        <button type="submit" disabled={enviando}>
          Entrar
        </button>
      </form>
    </main>
  );
}
