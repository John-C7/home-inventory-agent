import { defineConfig } from "@playwright/test";

/** The app in a browser of a phone's size, only to look at its screens (`npm run pictures`). It isn't how the app runs. */
export default defineConfig({
  testDir: "e2e", outputDir: "dist/test-results", timeout: 90_000, retries: process.env.CI ? 1 : 0,
  use: { viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, hasTouch: true, isMobile: true },
  projects: [{ name: "light", use: { colorScheme: "light" } }, { name: "dark", use: { colorScheme: "dark" } }],
});
