import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  // Source files win over the built ui.js in the repo root, so repeated builds stay correct.
  resolve: { extensions: [".tsx", ".ts", ".jsx", ".js", ".mjs", ".json"] },
  build: {
    outDir: "dist",
    rollupOptions: { output: { entryFileNames: "ui.js", assetFileNames: "ui.[ext]" } },
    emptyOutDir: true,
    sourcemap: false,
  },
  server: {
    host: "0.0.0.0",
    port: 5173,
    proxy: {
      "/api": "http://127.0.0.1:8000",
      "/webhook": "http://127.0.0.1:8000",
    },
  },
  preview: {
    host: "0.0.0.0",
    port: 4173,
  },
});
