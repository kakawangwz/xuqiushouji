import { defineConfig, devices } from "@playwright/test";

// Windows workstations in the hospital intranet cannot download Playwright's
// bundled Chromium, so local runs use the system Edge. CI keeps using Chromium.
const useSystemEdge =
  process.env.PLAYWRIGHT_BROWSER !== "chromium" && process.platform === "win32";

export default defineConfig({
  testDir: "./tests/e2e",
  timeout: 180_000,
  expect: { timeout: 10_000 },
  fullyParallel: false,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? "github" : "list",
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:5173",
    trace: "retain-on-failure",
    viewport: { width: 1440, height: 900 },
  },
  projects: useSystemEdge
    ? [{ name: "edge", use: { ...devices["Desktop Edge"], channel: "msedge" } }]
    : [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
