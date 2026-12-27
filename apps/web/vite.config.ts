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
              target:
                process.env.FB_ISOLATED_BROWSER === "1"
                  ? "http://host.docker.internal:8019"
                  : "http://host.docker.internal:8000",
              // Reuse connections across the Docker Desktop host bridge.
              agent: new Agent({
                keepAlive: true,
                maxFreeSockets: 8,
                family: 4,
              }),
            }
          : process.env.FB_ISOLATED_BROWSER === "1"
            ? "http://127.0.0.1:8019"
            : "http://127.0.0.1:8000",
    },
  },
});
