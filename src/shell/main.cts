import { app, BrowserWindow } from "electron";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { registerWorkspace } from "../review/adapters/desktop.cjs";

app
  .whenReady()
  .then(async () => {
    const entry = join(app.getAppPath(), "dist", "index.html");
    const window = new BrowserWindow({
      title: "Document Reviewer — Prototype",
      width: 1440,
      height: 900,
      minWidth: 850,
      minHeight: 650,
      autoHideMenuBar: true,
      webPreferences: {
        preload: join(__dirname, "preload.cjs"),
        nodeIntegration: false,
        contextIsolation: true,
        sandbox: true,
        webSecurity: true,
        webviewTag: false,
        devTools: false,
      },
    });
    window.webContents.session.setPermissionRequestHandler(
      (_contents, _permission, callback) => callback(false),
    );
    window.webContents.session.setPermissionCheckHandler(() => false);
    window.webContents.setWindowOpenHandler(() => ({ action: "deny" }));
    window.webContents.on("will-frame-navigate", (event) =>
      event.preventDefault(),
    );
    window.webContents.on("will-redirect", (event) => event.preventDefault());
    window.webContents.session.webRequest.onBeforeRequest(
      (details, callback) => {
        const protocol = new URL(details.url).protocol;
        callback({ cancel: !["file:", "blob:", "data:"].includes(protocol) });
      },
    );
    window.webContents.session.on("will-download", (event) =>
      event.preventDefault(),
    );
    registerWorkspace(window, pathToFileURL(entry).href);
    await window.loadFile(entry);
  })
  .catch(() => app.exit(1));

app.on("window-all-closed", () => app.quit());
