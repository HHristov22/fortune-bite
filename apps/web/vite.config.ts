import { Agent } from "node:http";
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
          ? {
              target: "http://host.docker.internal:8000",
              // Reuse connections across the Docker Desktop host bridge.
              agent: new Agent({
                keepAlive: true,
                maxFreeSockets: 8,
                family: 4,
              }),
            }
          : "http://127.0.0.1:8000",
    },
  },
});
