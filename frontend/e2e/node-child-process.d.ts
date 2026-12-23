// La única función de `node:child_process` que usa el e2e (sembrar el borrador). Como `entorno-node.d.ts`, evita
// depender de @types/node.
declare module "node:child_process" {
  export function execFileSync(archivo: string, argumentos: string[], opciones: { cwd: string; encoding: "utf8" }): string;
}
