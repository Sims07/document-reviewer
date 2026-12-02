import { defineConfig, devices } from "@playwright/test";
export default defineConfig({
  testDir: "./tests/e2e",
  workers: 1,
  use: { baseURL: "http://127.0.0.1:4173/document-reviewer/", trace: "off", screenshot: "off" },
  projects: [
    { name: "chromium", use: { ...devices["Desktop Chrome"] } },
    { name: "webkit", use: { ...devices["Desktop Safari"] } },
  ],
  webServer: {
    command: "npm run preview -- --port 4173 --strictPort --base /document-reviewer/",
    url: "http://127.0.0.1:4173/document-reviewer/",
    reuseExistingServer: !process.env.CI,
  },
});
