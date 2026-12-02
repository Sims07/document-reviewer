export interface LocalDocument {
  name: string;
  bytes: Uint8Array;
}

export interface WorkspacePort {
  readDocument(file: File): Promise<LocalDocument>;
  validateSource(url: string): string;
  openExternal(url: string): void;
}
