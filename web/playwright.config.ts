import { defineConfig, devices } from "@playwright/test";
import path from "node:path";
import os from "node:os";

/** Two apps, each on its own temporary data folder: an empty home for the API-led flow, and the invented sample
 * home for what you do on a screen (desktop and phone). Never your `data/`. */
const EMPTY = 8123, SAMPLE = 8124, HOSTED = 8125;
const dir = (name: string) => path.join(os.tmpdir(), `lastseen-e2e-${name}-${process.pid}-${Date.now()}`);
const backendPython = path.resolve(
  import.meta.dirname,
  "..",
  "backend",
  process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python",
);
const cli = (data: string) => `"${backendPython}" -m lastseen.cli --data "${data}"`;
const serve = (port: number, seeded: boolean) => {
  const run = cli(dir(seeded ? "sample" : "empty"));
  return {
    command: `${seeded ? `${run} seed && ` : ""}${run} serve --port ${port}`,
    url: `http://127.0.0.1:${port}/api/health`,
    // phone.spec.ts comes in by this name: the browser finds it by itself, and to lastseen it's another device
    env: { LASTSEEN_ALLOWED_HOSTS: "phone.localhost" },
    reuseExistingServer: false,
    timeout: 120_000,                                    // the sample is ~200 real commits
  };
};
// Several homes on one server (spec 065). The test makes its own invitations in this folder, as whoever runs the server would.
const hostFolder = (process.env.LASTSEEN_E2E_HOST ??= dir("host"));
const hosted = {
  // The browser takes *.localhost for a safe place, so the sign-in cookie works there without a certificate.
  command: `"${backendPython}" -m lastseen.cli host --folder "${hostFolder}" --address https://home.localhost:${HOSTED} serve --port ${HOSTED}`,
  url: `http://127.0.0.1:${HOSTED}/api/health`, reuseExistingServer: false, timeout: 60_000,
};
const onSample = { baseURL: `http://127.0.0.1:${SAMPLE}` };
const screens = /(look|studio|products|plan|move|report|labels|closet|catalog|phone|settings)\.spec\.ts/;

export default defineConfig({
  testDir: "./e2e",
  timeout: 45_000,
  retries: 0,
  workers: 1,                                            // the tests share one home per server
  reporter: [["list"]],
  use: { baseURL: `http://127.0.0.1:${EMPTY}`, headless: true, screenshot: "only-on-failure", actionTimeout: 8_000 },
  projects: [
    { name: "flow", testMatch: /inventory\.spec\.ts/ },
    { name: "demo", testMatch: /demo\.spec\.ts/, use: { ...onSample, viewport: { width: 1280, height: 720 }, deviceScaleFactor: 1.5 } },   // first, while the sample home is as it came
    { name: "desktop", testMatch: screens, use: { ...onSample, viewport: { width: 1280, height: 900 } } },
    { name: "phone", testMatch: screens, use: { ...devices["Pixel 7"], ...onSample, viewport: { width: 390, height: 844 } } },
    { name: "hosted", testMatch: /hosted\.spec\.ts/, use: { baseURL: `http://home.localhost:${HOSTED}`, viewport: { width: 1280, height: 900 } } },
    { name: "hosted-phone", testMatch: /hosted\.spec\.ts/, use: { ...devices["Pixel 7"], baseURL: `http://home.localhost:${HOSTED}`, viewport: { width: 390, height: 844 } } },
  ],
  webServer: [serve(EMPTY, false), serve(SAMPLE, true), hosted],
});
