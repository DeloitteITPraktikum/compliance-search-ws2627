import { defineConfig } from "@playwright/test";

const baseURL = "http://127.0.0.1:3198";

export default defineConfig({
  testDir: "./tests",
  use: {
    baseURL,
    viewport: { width: 1440, height: 900 },
    contextOptions: { reducedMotion: "no-preference" },
  },
  projects: [
    { name: "chromium", use: { browserName: "chromium" } },
    { name: "firefox", use: { browserName: "firefox" } },
    { name: "webkit", use: { browserName: "webkit" } },
  ],
  workers: 1,
  webServer: {
    command: "npm start -- --hostname 127.0.0.1 --port 3198",
    url: baseURL,
  },
});
