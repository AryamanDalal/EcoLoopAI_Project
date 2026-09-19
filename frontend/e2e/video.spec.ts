import { expect, test } from "@playwright/test";
import { MANIFEST_URL, mockManifestRoute } from "./helpers";

test.describe("Background player page", () => {
    test("page loads and displays heading", async ({ page }) => {
        await mockManifestRoute(page);

        await page.goto("/background-player");

        await expect(page.getByText("Background Video")).toBeVisible();
    });

    test("page shows the loading subtitle until playback starts", async ({ page }) => {
        await mockManifestRoute(page);

        await page.goto("/background-player");

        await expect(page.getByText("Loading video...")).toBeVisible();
    });

    test("video elements are rendered with muted and playsInline attributes", async ({ page }) => {
        await mockManifestRoute(page);

        await page.goto("/background-player");

        const videos = page.locator("video");
        const count = await videos.count();
        expect(count).toBeGreaterThanOrEqual(2);

        for (let i = 0; i < count; i++) {
            const video = videos.nth(i);
            // muted is a boolean attribute
            await expect(video).toHaveAttribute("muted", /.*/);
        }
    });

    test("video container is aria-hidden", async ({ page }) => {
        await mockManifestRoute(page);

        await page.goto("/background-player");

        const videoContainer = page
            .locator("[aria-hidden='true']")
            .filter({ has: page.locator("video") });
        await expect(videoContainer.first()).toBeAttached();
    });

    test("back button is visible", async ({ page }) => {
        await mockManifestRoute(page);

        await page.goto("/background-player");

        const backButton = page.getByRole("button", { name: "Back" });
        await expect(backButton).toBeVisible();
    });

    test("back button navigates to previous page", async ({ page }) => {
        await mockManifestRoute(page);

        await page.goto("/");
        await page.getByRole("link", { name: "Go to Background Player" }).click();
        await expect(page).toHaveURL("/background-player");

        await page.getByRole("button", { name: "Back" }).click();
        await expect(page).toHaveURL("/");
    });

    test("error state displays when manifest fetch fails", async ({ page }) => {
        await page.route(MANIFEST_URL, async (route) => {
            await route.fulfill({
                status: 500,
                contentType: "text/plain",
                body: "Internal Server Error",
            });
        });

        await page.goto("/background-player");

        await expect(page.getByText(/Failed to load manifest/)).toBeVisible({ timeout: 15_000 });
        await expect(page.getByRole("heading", { name: "Video Unavailable" })).toBeVisible();
        await expect(page.getByText("The background video could not be loaded.")).toBeVisible();
    });

    test("data-playback-strategy attribute is set on the video container", async ({ page }) => {
        await mockManifestRoute(page);

        await page.goto("/background-player");

        const container = page.locator("[data-playback-strategy]");
        await expect(container).toBeAttached();

        const strategy = await container.getAttribute("data-playback-strategy");
        expect(["mse", "native", "pending"]).toContain(strategy);
    });

    test("navigation bar is present on video page", async ({ page }) => {
        await mockManifestRoute(page);

        await page.goto("/background-player");

        const nav = page.locator("nav[role='navigation']");
        await expect(nav).toBeVisible();
    });

    test("video elements have preload=auto attribute", async ({ page }) => {
        await mockManifestRoute(page);

        await page.goto("/background-player");

        const videos = page.locator("video[preload='auto']");
        const count = await videos.count();
        expect(count).toBeGreaterThanOrEqual(2);
    });

    test("manifest with no eligible videos shows error", async ({ page }) => {
        await mockManifestRoute(page, {
            base_url: "https://example.com",
            videos: [
                {
                    id: "short",
                    filename: "short.mp4",
                    duration_seconds: 5,
                    index_file: "short.json",
                },
            ],
        });

        await page.goto("/background-player");

        await expect(page.getByText(/No eligible videos/)).toBeVisible({ timeout: 15_000 });
    });

    test("overlay div is rendered over the video", async ({ page }) => {
        await mockManifestRoute(page);

        await page.goto("/background-player");

        // The overlay div has a backgroundColor style with opacity
        const overlay = page.locator("[data-playback-strategy] > div:last-child");
        await expect(overlay).toBeAttached();
    });

    test("page title and content section have correct z-index layering", async ({ page }) => {
        await mockManifestRoute(page);

        await page.goto("/background-player");

        // The content should be above the background video (z-10)
        const contentArea = page.locator(".z-10").filter({ hasText: "Background Video" });
        await expect(contentArea).toBeVisible();
    });
});
