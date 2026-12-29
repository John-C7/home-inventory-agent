import { defineConfig } from "vitest/config";

// The parts without screens, in plain Node. No Expo and no React Native here: `src/core` must never need them.
export default defineConfig({ test: { include: ["test/**/*.test.ts"], testTimeout: 30_000 } });
