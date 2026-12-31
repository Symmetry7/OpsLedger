import { defineConfig } from "@playwright/test";
import { fileURLToPath } from "node:url";
import path from "node:path";

const root = fileURLToPath(new URL("..", import.meta.url));
const python = path.join(
  root,
  ".venv",
  process.platform === "win32" ? "Scripts/python.exe" : "bin/python",
);
export default defineConfig({
  testDir: "./tests",
  workers: 1,
  retries: 0,
  timeout: 30000,
  reporter: [
    ["list"],
    ["json", { outputFile: "../tmp/phase6-playwright-results.json" }],
  ],
  outputDir: "../tmp/phase6-browser-results",
  use: {
    baseURL: "http://127.0.0.1:5174",
    channel: "chrome",
    viewport: { width: 1440, height: 900 },
    screenshot: "only-on-failure",
    trace: "off",
  },
  // No browser traces/HAR: they could contain session capabilities in request headers.
  webServer: [
    {
      command: `"${python}" backend/scripts/frontend_test_server.py`,
      cwd: root,
      url: "http://127.0.0.1:8010/health",
      reuseExistingServer: !process.env.CI,
      timeout: 60000,
    },
    {
      command: "npm run dev --workspace frontend -- --port 5174",
      cwd: root,
      url: "http://127.0.0.1:5174",
      env: { VITE_API_BASE_URL: "http://127.0.0.1:8010" },
      reuseExistingServer: !process.env.CI,
      timeout: 60000,
    },
  ],
});
