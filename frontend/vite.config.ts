import { resolve } from "node:path"
import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vite"

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { host: "127.0.0.1", port: 5173, strictPort: true },
  optimizeDeps: {
    // Pre-bundle pdf.js in dev: on first PDF open Vite would otherwise discover the dep,
    // re-optimize and reload the page, which made the first inspector open feel slow.
    include: ["react-pdf", "pdfjs-dist"],
  },
  resolve: {
    alias: {
      "@": resolve(import.meta.dirname, "./src"),
    },
  },
})
