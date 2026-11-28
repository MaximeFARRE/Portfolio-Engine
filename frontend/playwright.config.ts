import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./tests/e2e",
  fullyParallel: false,
  workers: 1,
  use: { baseURL: "http://127.0.0.1:5173", browserName: "chromium" },
  webServer: [
    { command: "uv run --locked python frontend/tests/e2e_server.py", cwd: "..", url: "http://127.0.0.1:8000/openapi.json", reuseExistingServer: false, timeout: 60000 },
    { command: "npm run dev -- --port 5173 --strictPort", url: "http://127.0.0.1:5173", reuseExistingServer: false, timeout: 60000 },
  ],
});
