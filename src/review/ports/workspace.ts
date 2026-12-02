import type { SourceId } from "../domain/navigation";

export interface Bounds {
  x: number;
  y: number;
  width: number;
  height: number;
}
export interface LocalDocument {
  name: string;
  bytes: Uint8Array;
}
export interface Result {
  ok: boolean;
  message: string;
}
export interface SourceStatus {
  source: SourceId;
  message: string;
}
export interface WorkspacePort {
  chooseDocument(): Promise<LocalDocument | null>;
  openOriginal(): Promise<Result>;
  load(source: SourceId, url: string, origins: string): Promise<Result>;
  close(source: SourceId): Promise<void>;
  layout(source: SourceId, bounds: Bounds): Promise<void>;
  external(url: string): Promise<Result>;
  onStatus(listener: (status: SourceStatus) => void): () => void;
}
