import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// A interface compilada vai para backend/app/static, servida pelo próprio FastAPI (um único serviço).
export default defineConfig({
  plugins: [react()],
  build: { outDir: "../backend/app/static", emptyOutDir: true, sourcemap: false },
  server: { port: 5173, proxy: { "/api": "http://localhost:8000", "/health": "http://localhost:8000" } },
});
