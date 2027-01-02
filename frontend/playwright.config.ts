import { defineConfig } from "@playwright/test";
import { fileURLToPath } from "node:url";
import path from "node:path";

const root = fileURLToPath(new URL("..", import.meta.url));
const python =
  process.env.OPSLEDGER_TEST_PYTHON ??
  path.join(
    root,
    ".venv",
    process.platform === "win32" ? "Scripts/python.exe" : "bin/python",
  );
const webPort =
  process.env.OPSLEDGER_TEST_WEB_PORT ??
  process.env.OPSLEDGER_TEST_FRONTEND_PORT ??
  "5174";
const web = "http://127.0.0.1:" + webPort;
const backend =
  process.env.OPSLEDGER_TEST_API ??
  `http://127.0.0.1:${process.env.OPSLEDGER_TEST_BACKEND_PORT ?? "8010"}`;
// Tests and the app must share one disposable backend, including on alternate ports.
process.env.OPSLEDGER_TEST_API = backend;
export default defineConfig({
  testDir: "./tests",
  workers: 1,
  retries: 0,
  timeout: 30000,
  reporter: [
    ["list"],
    [
      "json",
      {
        outputFile:
          process.env.OPSLEDGER_TEST_REPORT ??
          "../tmp/phase6-playwright-results.json",
      },
    ],
  ],
  outputDir:
    process.env.OPSLEDGER_TEST_OUTPUT ?? "../tmp/phase6-browser-results",
  use: {
    baseURL: web,
    channel: "chrome",
    viewport: { width: 1440, height: 900 },
    screenshot: "only-on-failure",
    trace: "off",
    storageState: {
      cookies: [],
      origins: [
        {
          origin: web,
          localStorage: [{ name: "opsledger.welcome.v1", value: "dismissed" }],
        },
      ],
    },
  },
  // No browser traces/HAR: they could contain session capabilities in request headers.
  webServer: [
    {
      command: `"${python}" backend/scripts/frontend_test_server.py`,
      cwd: root,
      url: backend + "/health",
      env: {
        OPSLEDGER_TEST_WEB: web,
        OPSLEDGER_TEST_API_PORT: new URL(backend).port,
      },
      reuseExistingServer: !process.env.CI,
      timeout: process.env.TEST_DATABASE_URL ? 180000 : 60000,
    },
    {
      command:
        "npm run dev --workspace frontend -- --bypass-lock --strictPort --port " +
        webPort,
      cwd: root,
      url: web,
      env: { VITE_API_BASE_URL: backend },
      reuseExistingServer: !process.env.CI,
      timeout: 60000,
    },
  ],
});
