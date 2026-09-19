// Playwright configuration for the end-to-end suite in ./e2e.
//
// The suite runs against a production build: run `npm run build` first, because the
// webServer below starts `next start`, not `next dev`. No backend is needed: the specs
// mock the API calls they depend on with page.route(), and unmocked probes fail
// harmlessly against Next's 404, so the tests stay deterministic in CI.
import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
    testDir: "./e2e",
    timeout: 45_000,
    retries: 1,
    use: {
        baseURL: "http://127.0.0.1:3100",
        trace: "retain-on-failure",
        screenshot: "only-on-failure",
    },
    projects: [
        {
            name: "chromium",
            use: { ...devices["Desktop Chrome"] },
        },
        {
            name: "firefox",
            use: { ...devices["Desktop Firefox"] },
        },
        {
            name: "webkit",
            use: { ...devices["Desktop Safari"] },
        },
        {
            name: "mobile-chrome",
            use: {
                ...devices["Pixel 5"],
                viewport: { width: 375, height: 812 },
            },
        },
    ],
    // Port 3100 keeps the suite clear of a `next dev` server on 3000.
    webServer: {
        command: "npm run start -- --hostname 127.0.0.1 --port 3100",
        url: "http://127.0.0.1:3100",
        reuseExistingServer: false,
        timeout: 120_000,
    },
});
