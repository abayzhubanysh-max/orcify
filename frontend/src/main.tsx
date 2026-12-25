import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import App from "./App";
import "./index.css";
import "./look.css";
import "./assistant.css";
import { installPress } from "./lib/press";

const root = document.getElementById("root");
if (!root) throw new Error("#root not found");

installPress();

createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
