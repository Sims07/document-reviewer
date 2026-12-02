import { contextBridge, ipcRenderer } from "electron";
import type { WorkspacePort, SourceStatus } from "../review/ports/workspace";

const api: WorkspacePort = {
  chooseDocument: () => ipcRenderer.invoke("review:choose"),
  openOriginal: () => ipcRenderer.invoke("review:original"),
  load: (source, url, origins) =>
    ipcRenderer.invoke("review:load", source, url, origins),
  close: (source) => ipcRenderer.invoke("review:close", source),
  layout: (source, bounds) =>
    ipcRenderer.invoke("review:layout", source, bounds),
  external: (url) => ipcRenderer.invoke("review:external", url),
  onStatus: (listener) => {
    const handler = (_event: Electron.IpcRendererEvent, status: SourceStatus) =>
      listener(status);
    ipcRenderer.on("review:status", handler);
    return () => {
      ipcRenderer.removeListener("review:status", handler);
    };
  },
};
contextBridge.exposeInMainWorld("reviewer", api);
