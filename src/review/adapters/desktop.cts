import {
  BrowserWindow,
  WebContentsView,
  session,
  shell,
  dialog,
  ipcMain,
} from "electron";
import type { IpcMainInvokeEvent } from "electron";
import { open } from "node:fs/promises";
import { basename, extname } from "node:path";
import { randomUUID } from "node:crypto";
import {
  allowsNavigation,
  isSourceId,
  navigationPolicy,
  secureUrl,
} from "../domain/navigation";
import type { SourceId } from "../domain/navigation";
import type { Bounds, LocalDocument, Result } from "../ports/workspace";

const maxBytes = 20 * 1024 * 1024;
const channels = [
  "choose",
  "original",
  "load",
  "close",
  "layout",
  "external",
] as const;
const success = (message: string): Result => ({ ok: true, message });
const failure = (message: string): Result => ({ ok: false, message });

export function registerWorkspace(window: BrowserWindow, trustedUrl: string) {
  const views = new Map<SourceId, WebContentsView>();
  const rectangles = new Map<SourceId, Bounds>();
  let selectedPath: string | undefined;
  let selecting = false;
  const verify = (event: IpcMainInvokeEvent) => {
    if (
      event.sender !== window.webContents ||
      event.senderFrame !== window.webContents.mainFrame ||
      event.senderFrame.url !== trustedUrl
    ) {
      throw new Error("Requête non autorisée.");
    }
  };
  const publish = (source: SourceId, message: string) => {
    if (!window.isDestroyed())
      window.webContents.send("review:status", { source, message });
  };
  const close = (source: SourceId) => {
    const view = views.get(source);
    if (!view) return;
    views.delete(source);
    if (!window.isDestroyed()) window.contentView.removeChildView(view);
    if (!view.webContents.isDestroyed()) view.webContents.close();
  };
  const applyBounds = (source: SourceId) => {
    const view = views.get(source);
    const rect = rectangles.get(source);
    if (!view || !rect || window.isDestroyed()) return;
    const [w = 0, h = 0] = window.getContentSize();
    const x = Math.min(w, Math.max(0, Math.round(rect.x)));
    const y = Math.min(h, Math.max(0, Math.round(rect.y)));
    view.setBounds({
      x,
      y,
      width: Math.min(w - x, Math.max(0, Math.round(rect.width))),
      height: Math.min(h - y, Math.max(0, Math.round(rect.height))),
    });
  };
  ipcMain.handle(
    "review:choose",
    async (event): Promise<LocalDocument | null> => {
      verify(event);
      if (selecting) return null;
      selecting = true;
      try {
        const result = await dialog.showOpenDialog(window, {
          properties: ["openFile"],
          filters: [{ name: "Document Word", extensions: ["docx"] }],
        });
        const path = result.filePaths[0];
        if (result.canceled || !path) return null;
        if (extname(path).toLowerCase() !== ".docx") throw new Error();
        const handle = await open(path, "r");
        try {
          const stat = await handle.stat();
          if (!stat.isFile() || stat.size > maxBytes || stat.size < 4)
            throw new Error();
          const bytes = Buffer.alloc(stat.size + 1);
          let offset = 0;
          while (offset < bytes.length) {
            const result = await handle.read(
              bytes,
              offset,
              bytes.length - offset,
              offset,
            );
            if (!result.bytesRead) break;
            offset += result.bytesRead;
          }
          if (offset !== stat.size || bytes[0] !== 0x50 || bytes[1] !== 0x4b)
            throw new Error();
          selectedPath = path;
          return {
            name: basename(path),
            bytes: new Uint8Array(bytes.subarray(0, offset)),
          };
        } finally {
          await handle.close();
        }
      } catch {
        throw new Error("Impossible de lire ce DOCX (20 Mio maximum).");
      } finally {
        selecting = false;
      }
    },
  );
  ipcMain.handle("review:original", async (event): Promise<Result> => {
    verify(event);
    if (!selectedPath) return failure("Aucun document sélectionné.");
    try {
      const result = await shell.openPath(selectedPath);
      return result
        ? failure("Impossible d’ouvrir Word.")
        : success("Document ouvert dans l’application associée.");
    } catch {
      return failure("Impossible d’ouvrir Word.");
    }
  });
  ipcMain.handle(
    "review:load",
    async (
      event,
      source: unknown,
      url: unknown,
      additional: unknown,
    ): Promise<Result> => {
      verify(event);
      if (!isSourceId(source)) return failure("Source invalide.");
      let policy: ReturnType<typeof navigationPolicy>;
      try {
        policy = navigationPolicy(url, additional);
      } catch {
        return failure("URL HTTPS ou origines SSO invalides.");
      }
      close(source);
      const profile = session.fromPartition("review-" + randomUUID(), {
        cache: false,
      });
      profile.setPermissionRequestHandler((_contents, _permission, callback) =>
        callback(false),
      );
      profile.setPermissionCheckHandler(() => false);
      profile.on("will-download", (event) => event.preventDefault());
      const view = new WebContentsView({
        webPreferences: {
          session: profile,
          nodeIntegration: false,
          contextIsolation: true,
          sandbox: true,
          webSecurity: true,
          webviewTag: false,
          allowRunningInsecureContent: false,
          devTools: false,
        },
      });
      views.set(source, view);
      const contents = view.webContents;
      contents.setWindowOpenHandler(() => {
        publish(
          source,
          "Fenêtre secondaire bloquée. Utiliser le navigateur approuvé si nécessaire.",
        );
        return { action: "deny" };
      });
      const check = (event: Electron.Event, url: string) => {
        if (!allowsNavigation(url, policy.origins)) {
          event.preventDefault();
          publish(
            source,
            "Navigation bloquée : vérifier les origines SSO autorisées.",
          );
        }
      };
      contents.on("will-frame-navigate", (event) => check(event, event.url));
      contents.on("will-redirect", (event) => check(event, event.url));
      contents.on(
        "did-fail-load",
        (_event, code, _description, _url, isMainFrame) => {
          if (isMainFrame && code !== -3)
            publish(
              source,
              "Chargement impossible. Vérifier la connexion ou ouvrir dans le navigateur.",
            );
        },
      );
      contents.on("render-process-gone", () => {
        if (views.get(source) === view) {
          close(source);
          publish(source, "Vue interrompue. Ouvrir à nouveau.");
        }
      });
      window.contentView.addChildView(view);
      applyBounds(source);
      try {
        await contents.loadURL(policy.url);
        return views.get(source) === view
          ? success("Source chargée.")
          : failure("Ouverture annulée.");
      } catch {
        if (views.get(source) === view) close(source);
        return failure(
          "Chargement impossible ou redirection bloquée. Vérifier les origines SSO.",
        );
      }
    },
  );
  ipcMain.handle("review:close", (event, source: unknown) => {
    verify(event);
    if (isSourceId(source)) close(source);
  });
  ipcMain.handle("review:layout", (event, source: unknown, bounds: unknown) => {
    verify(event);
    if (!isSourceId(source) || typeof bounds !== "object" || bounds === null)
      return;
    const rect = bounds as Record<string, unknown>;
    const { x, y, width, height } = rect;
    if (
      typeof x !== "number" ||
      typeof y !== "number" ||
      typeof width !== "number" ||
      typeof height !== "number" ||
      ![x, y, width, height].every(Number.isFinite)
    )
      return;
    rectangles.set(source, { x, y, width, height });
    applyBounds(source);
  });
  ipcMain.handle(
    "review:external",
    async (event, url: unknown): Promise<Result> => {
      verify(event);
      try {
        await shell.openExternal(secureUrl(url).href);
        return success("Lien transmis au navigateur par défaut.");
      } catch {
        return failure("Impossible d’ouvrir cette URL HTTPS.");
      }
    },
  );
  window.on("resize", () => {
    for (const source of views.keys()) applyBounds(source);
  });
  window.on("closed", () => {
    for (const source of views.keys()) close(source);
    for (const channel of channels) ipcMain.removeHandler("review:" + channel);
    selectedPath = undefined;
  });
}
