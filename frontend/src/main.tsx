import React from "react";
import { createRoot } from "react-dom/client";
import { TerminalShell } from "./shell/TerminalShell";
import "./styles/app.css";

createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <TerminalShell />
  </React.StrictMode>,
);
