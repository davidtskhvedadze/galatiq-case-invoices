import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// `npm run build` writes the finished page into dist/, which server.py serves and which is committed.
// A reviewer therefore needs only Python: `python server.py`.
export default defineConfig({
  plugins: [react()],
  base: "./",
  build: {
    outDir: "dist",
    emptyOutDir: true,
    // Fixed file names, so a rebuild changes the same three files instead of adding hashed ones.
    rollupOptions: { output: { entryFileNames: "app.js", assetFileNames: "app.[ext]" } },
  },
  // `npm run dev` serves the page with hot reload and sends API calls to the Python server.
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
});
