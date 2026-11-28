import { defineConfig, devices } from "@playwright/test";

/** Expects the backend on :8000 and the frontend on :3000 (see README);
 * CI starts both before running this suite. */
export default defineConfig({
  testDir: "tests/e2e",
  // keep artefacts outside the app folder: writes inside it make `next dev` hot-reload mid-test
  outputDir: "../.playwright-results",
  testMatch: ["**/*.spec.ts", "**/*.capture.ts"],
  timeout: 180_000,
  expect: { timeout: 60_000 },
  fullyParallel: false,
  retries: process.env.CI ? 1 : 0,
  reporter: [["list"]],
  use: { baseURL: process.env.E2E_BASE_URL ?? "http://localhost:3000", trace: "retain-on-failure" },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"] }, grepInvert: /responsive/ },
    { name: "mobile", use: { ...devices["Pixel 7"] }, grep: /responsive/ },
  ],
});
