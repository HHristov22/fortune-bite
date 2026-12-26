import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwind from "@tailwindcss/vite";
export default defineConfig({
  plugins: [react(), tailwind()],
  server: {
    port: 5189,
    strictPort: true,
    proxy: {
      "/api":
        process.env.E2E_DOCKER === "1"
          ? "http://host.docker.internal:8000"
          : "http://127.0.0.1:8000",
    },
  },
});
