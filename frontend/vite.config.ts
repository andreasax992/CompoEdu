import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import path from "node:path";

// La compilación va directamente a la carpeta que sirve el backend FastAPI.
export default defineConfig({
  plugins: [react()],
  base: "/",
  build: {
    outDir: path.resolve(__dirname, "../backend/compoedu/web/dist"),
    emptyOutDir: true,
    chunkSizeWarningLimit: 2500,
  },
  server: {
    port: 5173,
    proxy: { "/api": process.env.COMPOEDU_API ?? "http://127.0.0.1:8000" },
  },
});
