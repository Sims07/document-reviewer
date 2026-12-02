import { defineConfig } from "vite";

export default defineConfig({
  build: {
    outDir: "desktop/python/document_reviewer/preview_assets",
    emptyOutDir: true,
    copyPublicDir: false,
    lib: {
      entry: "src/review/ui/desktopPreview.ts",
      name: "DocumentReviewerPreview",
      formats: ["iife"],
      fileName: () => "preview.js",
    },
  },
});
