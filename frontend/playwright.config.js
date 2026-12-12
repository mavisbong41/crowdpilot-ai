import { defineConfig } from "@playwright/test";
import { tmpdir } from "node:os";
import { join } from "node:path";

export default defineConfig({
  testDir: "./e2e",
  workers: 1,
  timeout: 35000,
  use: {
    baseURL: "http://127.0.0.1:39191",
    channel: process.env.BROWSER_CHANNEL || undefined,
  },
  webServer: [
    {
      command: "python -m uvicorn main:app --host 127.0.0.1 --port 38191",
      cwd: "../backend",
      env: { DEMO_MODE: "true", PLANNING_DEMO_DB: join(tmpdir(), "crowdpilot-test-" + process.pid + ".sqlite3") },
      url: "http://127.0.0.1:38191/api/planning/mode",
      timeout: 90000,
    },
    {
      command: "npm run dev -- --host 127.0.0.1 --port 39191 --strictPort",
      env: { TEST_API_PORT: "38191" },
      url: "http://127.0.0.1:39191",
    },
  ],
});
