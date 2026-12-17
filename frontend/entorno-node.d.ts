// Lo único de Node que usan la configuración y el e2e: las variables de entorno. Evita depender de @types/node,
// que P5 no aprobó.
declare const process: { env: Record<string, string | undefined> };
