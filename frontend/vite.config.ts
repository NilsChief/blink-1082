import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    // During development, API calls go to the Python app.
    proxy: { "/api": "http://127.0.0.1:8000" },
  },
});
