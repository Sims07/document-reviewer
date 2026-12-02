import { secureUrl } from "../domain/navigation";
import type { LocalDocument, WorkspacePort } from "../ports/workspace";

const maxBytes = 20 * 1024 * 1024;

export const browserWorkspace: WorkspacePort = {
  async readDocument(file): Promise<LocalDocument> {
    if (!/\.docx$/i.test(file.name) || file.size < 4 || file.size > maxBytes) {
      throw new Error("DOCX requis (20 Mio maximum).");
    }
    const bytes = new Uint8Array(await file.arrayBuffer());
    if (bytes[0] !== 0x50 || bytes[1] !== 0x4b) {
      throw new Error("Document Word invalide.");
    }
    return { name: file.name, bytes };
  },
  validateSource(url) {
    const target = secureUrl(url);
    if (target.origin === window.location.origin) {
      throw new Error("Une source externe est requise.");
    }
    return target.href;
  },
  openExternal(url) {
    const target = secureUrl(url);
    window.open(
      target.href,
      "_blank",
      "noopener,noreferrer,popup,width=900,height=800",
    );
  },
};
