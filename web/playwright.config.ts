import { defineConfig } from "@playwright/test";
import path from "node:path";
import os from "node:os";

const port = 8123;
const e2eDataDir = path.join(os.tmpdir(), `lastseen-e2e-${Date.now()}`);
const backendPython = path.resolve(
  import.meta.dirname,
  "..",
  "backend",
  process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python",
);

export default defineConfig({
  testDir: "./e2e",
  timeout: 45_000,
  retries: 0,
  use: {
    baseURL: `http://127.0.0.1:${port}`,
    headless: true,
  },
  webServer: {
    command: `"${backendPython}" -m lastseen.cli --data "${e2eDataDir}" serve --port ${port}`,
    url: `http://127.0.0.1:${port}/api/health`,
    reuseExistingServer: false,
    timeout: 30_000,
  },
});
