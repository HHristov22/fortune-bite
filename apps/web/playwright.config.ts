import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "tests",
  timeout: 60000,
  workers: 1,
  use: { baseURL: "http://localhost:5189" },
  projects: ["chromium", "firefox", "webkit"].map((name) => ({
    name,
    use: { browserName: name as "chromium" | "firefox" | "webkit" },
  })),
  webServer: {
    command:
      process.env.E2E_DOCKER === "1"
        ? "npm run build && npx vite preview --port 5189 --strictPort"
        : "npm run dev",
    url: "http://localhost:5189",
    reuseExistingServer: true,
  },
});
