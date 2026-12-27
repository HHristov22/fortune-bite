import { defineConfig } from "@playwright/test";
const isolated = process.env.FB_ISOLATED_BROWSER === "1";
const url = isolated ? "http://localhost:5190" : "http://localhost:5189";
export default defineConfig({
  testDir: "tests",
  timeout: 60000,
  workers: 1,
  use: { baseURL: url },
  projects: ["chromium", "firefox", "webkit"].map((name) => ({
    name,
    use: { browserName: name as "chromium" | "firefox" | "webkit" },
  })),
  webServer: {
    command: isolated
      ? "npm run build && npx vite preview --port 5190 --strictPort"
      : process.env.E2E_DOCKER === "1"
        ? "npm run build && npx vite preview --port 5189 --strictPort"
        : "npm run dev",
    url,
    reuseExistingServer: !isolated,
  },
});
