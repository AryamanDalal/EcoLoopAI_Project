import { expect, test } from "@playwright/test";
import { MANIFEST_URL, mockManifest, mockManifestRoute } from "./helpers";

test.describe("Video performance", () => {
    test("background player page loads within acceptable time threshold", async ({ page }) => {
        await mockManifestRoute(page);

        const startTime = Date.now();
        await page.goto("/background-player");
        await expect(page.getByText("Background Video")).toBeVisible();
        const loadTime = Date.now() - startTime;

        // Page should load within 10 seconds (generous for CI environments)
        expect(loadTime).toBeLessThan(10_000);
    });

    test("no console errors during initial page load", async ({ page }) => {
        const consoleErrors: string[] = [];
        page.on("console", (msg) => {
            if (msg.type() === "error") {
                consoleErrors.push(msg.text());
            }
        });

        await mockManifestRoute(page);

        await page.goto("/background-player");
        await page.waitForTimeout(2000);

        // Filter out expected network errors (video fetch failures in test env are expected)
        const unexpectedErrors = consoleErrors.filter(
            (err) =>
                !err.includes("[Player]") &&
                !err.includes("net::ERR") &&
                !err.includes("Failed to load resource") &&
                !err.includes("TimingWorker")
        );

        expect(unexpectedErrors).toHaveLength(0);
    });

    test("video resources are cleaned up on navigation away", async ({ page }) => {
        await mockManifestRoute(page);

        await page.goto("/background-player");
        await expect(page.getByText("Background Video")).toBeVisible();

        // Count video elements before navigation
        const videoCountBefore = await page.locator("video").count();
        expect(videoCountBefore).toBeGreaterThanOrEqual(2);

        // Navigate away
        await page.goto("/");
        await expect(page.locator("h1#site-title")).toBeVisible();

        // The background player page's BackgroundVideoPlayer videos should no longer be in the DOM
        const backgroundPlayerVideos = await page.locator("[data-playback-strategy] video").count();
        expect(backgroundPlayerVideos).toBe(0);
    });

    test("visibility change triggers recovery mechanism", async ({ page }) => {
        await mockManifestRoute(page);

        await page.goto("/background-player");
        await expect(page.getByText("Background Video")).toBeVisible();

        // Simulate visibility change
        await page.evaluate(() => {
            Object.defineProperty(document, "visibilityState", {
                value: "hidden",
                writable: true,
                configurable: true,
            });
            document.dispatchEvent(new Event("visibilitychange"));
        });

        await page.waitForTimeout(200);

        await page.evaluate(() => {
            Object.defineProperty(document, "visibilityState", {
                value: "visible",
                writable: true,
                configurable: true,
            });
            document.dispatchEvent(new Event("visibilitychange"));
        });

        // Page should still be functional after visibility recovery
        await expect(page.getByText("Background Video")).toBeVisible();
    });

    test("playback strategy is detected correctly", async ({ page }) => {
        await mockManifestRoute(page);

        await page.goto("/background-player");

        // Wait for strategy detection
        await page.waitForFunction(
            () => {
                const el = document.querySelector("[data-playback-strategy]");
                return el && el.getAttribute("data-playback-strategy") !== "pending";
            },
            { timeout: 10_000 }
        );

        const strategy = await page
            .locator("[data-playback-strategy]")
            .getAttribute("data-playback-strategy");

        expect(["mse", "native"]).toContain(strategy);
    });

    test("home page background video has correct autoplay attributes", async ({ page }) => {
        await page.goto("/");

        const heroVideo = page.locator("section#splash video");
        await expect(heroVideo).toBeAttached();

        // Check autoplay attributes for proper silent autoplay
        const isMuted = await heroVideo.evaluate((el: HTMLVideoElement) => el.muted);
        expect(isMuted).toBe(true);

        const hasPlaysInline = await heroVideo.evaluate((el: HTMLVideoElement) => el.playsInline);
        expect(hasPlaysInline).toBe(true);
    });

    test("background player page keeps its DOM bounded and stable while loading", async ({
        page,
    }) => {
        await mockManifestRoute(page);

        await page.goto("/background-player");
        await expect(page.getByText("Background Video")).toBeVisible();

        const countNodes = () => page.evaluate(() => document.querySelectorAll("*").length);

        // The slot-machine intro alone renders roughly 1,200 reel nodes, so the bound
        // guards against runaway growth rather than a lean page.
        const initialCount = await countNodes();
        expect(initialCount).toBeLessThan(2000);

        // The intro animates continuously; it must reuse nodes, not accumulate them.
        await page.waitForTimeout(1500);
        const laterCount = await countNodes();
        expect(Math.abs(laterCount - initialCount)).toBeLessThan(50);
    });

    test("manifest network request completes successfully with mock", async ({ page }) => {
        let manifestRequested = false;

        await page.route(MANIFEST_URL, async (route) => {
            manifestRequested = true;
            await route.fulfill({
                status: 200,
                contentType: "application/json",
                body: JSON.stringify(mockManifest),
            });
        });

        await page.goto("/background-player");
        await page.waitForTimeout(1000);

        expect(manifestRequested).toBe(true);
    });

    test("video container has the page's overlay opacity", async ({ page }) => {
        await mockManifestRoute(page);

        await page.goto("/background-player");

        // The background-player page passes overlayOpacity={0.22} to BackgroundVideoPlayer
        const overlayBg = await page.evaluate(() => {
            const container = document.querySelector("[data-playback-strategy]");
            if (!container) return null;
            const overlay = container.querySelector("div:last-child") as HTMLElement;
            return overlay?.style.backgroundColor ?? null;
        });

        expect(overlayBg).toBe("rgba(0, 0, 0, 0.22)");
    });
});
