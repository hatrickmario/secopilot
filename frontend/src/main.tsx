import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { Aplicacion } from "./Aplicacion";

createRoot(document.getElementById("raiz")!).render(
  <StrictMode>
    <Aplicacion />
  </StrictMode>,
);
