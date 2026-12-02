import { createRoot } from "react-dom/client";
import { Workspace } from "./review/ui/Workspace";
import { browserWorkspace } from "./review/adapters/browser";
import "./shared/ui/design-system/tokens.css";

const root = document.getElementById("root");
if (!root) throw new Error("Racine absente.");
createRoot(root).render(<Workspace port={browserWorkspace} />);

if (import.meta.env.PROD && "serviceWorker" in navigator) {
  void navigator.serviceWorker
    .register(new URL("sw.js", document.baseURI), { scope: "./" })
    .catch(() => {
      // The application remains usable online when offline support is denied.
    });
}
