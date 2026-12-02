import { createRoot } from "react-dom/client";
import { Workspace } from "./review/ui/Workspace";
import type { WorkspacePort } from "./review/ports/workspace";
import "./shared/ui/design-system/tokens.css";

declare global {
  interface Window {
    reviewer: WorkspacePort;
  }
}
const root = document.getElementById("root");
if (!root) throw new Error("Racine absente.");
createRoot(root).render(<Workspace port={window.reviewer} />);
