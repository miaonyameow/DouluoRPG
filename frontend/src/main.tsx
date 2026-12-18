import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./index.css";
import "./journal.css";
import "./records.css";
import "./book.css";
import "./components/pixel/wardrobe/wardrobe.css";
import App from "./App";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
