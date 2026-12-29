import { defineConfig, devices } from "@playwright/test";

const url = process.env.UNFLIP_URL ?? "http://localhost:8010";
export default defineConfig({
  testDir: "e2e", timeout: 40_000, fullyParallel: true, workers: 3, reporter: "line",
  use: { baseURL: url },
  projects: [
    { name: "desktop", use: { viewport: { width: 1280, height: 900 } } },
    { name: "phone", use: { ...devices["Pixel 7"], viewport: { width: 360, height: 740 } } },
  ],
  webServer: process.env.UNFLIP_URL ? undefined : {
    command: "cd ../backend && rm -f /tmp/unflip-e2e.db* && python -m uvicorn app.main:app --port 8010",
    env: { DATABASE_URL: "sqlite:////tmp/unflip-e2e.db", UNFLIP_DEMO: `${import.meta.dirname}/e2e/fixtures/synthetic_demo.json`, ADAPTION_API_KEY: "" },
    url: `${url}/api/health`, reuseExistingServer: false,
  },
});
