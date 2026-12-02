import { secureUrl } from "../domain/navigation";
import { popupFeatures, reviewLayout } from "../domain/windowLayout";
import type { LocalDocument, WorkspacePort } from "../ports/workspace";

function screenArea() {
  // Chromium exposes the available screen origin on supported platforms.
  const screen: Screen & { availLeft?: number; availTop?: number } =
    window.screen;
  return {
    left: screen.availLeft ?? 0,
    top: screen.availTop ?? 0,
    width: screen.availWidth,
    height: screen.availHeight,
  };
}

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
  openExternal(url, placement) {
    const target = browserWorkspace.validateSource(url);
    const features = placement
      ? popupFeatures(
          reviewLayout(screenArea(), placement.width)[placement.source],
        )
      : "noopener,noreferrer";
    // No handle is retained: noopener protects the application and may return null
    // even when a window was opened successfully.
    window.open(target, "_blank", features);
  },
  positionDocument(width) {
    const bounds = reviewLayout(screenArea(), width).document;
    window.moveTo(bounds.left, bounds.top);
    window.resizeTo(bounds.width, bounds.height);
  },
};
