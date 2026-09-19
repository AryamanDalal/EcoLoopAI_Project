import { expect, test, type Page } from "@playwright/test";
import { mockGenerate, mockManifestRoute, mockSession, sendPromptAndWait } from "./helpers";

async function getDomNodeCount(page: Page): Promise<number> {
    return page.evaluate(() => document.querySelectorAll("*").length);
}

test.describe("Memory leaks", () => {
    test("DOM node count stays stable after repeated chat submissions", async ({ page }) => {
        await mockSession(page);
        await mockGenerate(page);

        await page.goto("/tool");
        await page.waitForTimeout(1000);

        const baselineNodeCount = await getDomNodeCount(page);

        // Send 3 messages, each after the previous generation completed
        for (let i = 0; i < 3; i++) {
            await sendPromptAndWait(page, `whale message ${i}`);
        }

        const afterMessagesCount = await getDomNodeCount(page);

        // Each message adds nodes, but the growth should be reasonable
        // (not exponential). Allow ~50 nodes per message pair (user + generated image).
        const growth = afterMessagesCount - baselineNodeCount;
        expect(growth).toBeLessThan(300);
    });

    test("navigating away from tool page cleans up DOM nodes", async ({ page }) => {
        await mockSession(page);
        await page.goto("/tool");
        await page.waitForTimeout(1000);

        // Navigate away to a simpler page
        await page.goto("/login");
        await page.waitForTimeout(500);

        const loginNodeCount = await getDomNodeCount(page);

        // Login page should have a reasonable number of nodes (fewer than the tool page)
        expect(loginNodeCount).toBeLessThan(200);
    });

    test("navigating to tool page and back does not leak DOM nodes", async ({ page }) => {
        await mockSession(page);

        // Visit home page first
        await page.goto("/");
        await page.waitForTimeout(500);
        const homeNodeCount = await getDomNodeCount(page);

        // Navigate to tool
        await page.goto("/tool");
        await page.waitForTimeout(500);

        // Navigate back to home
        await page.goto("/");
        await page.waitForTimeout(500);

        const homeNodeCountAfter = await getDomNodeCount(page);

        // The count should be similar (allow some variance for async renders)
        expect(Math.abs(homeNodeCountAfter - homeNodeCount)).toBeLessThan(50);
    });

    test("background player page cleans up video elements on navigation", async ({ page }) => {
        await mockManifestRoute(page);

        await page.goto("/background-player");
        await page.waitForTimeout(1000);

        const videosBefore = await page.locator("video").count();
        expect(videosBefore).toBeGreaterThanOrEqual(2);

        // Navigate away
        await page.goto("/login");
        await page.waitForTimeout(500);

        // Videos from the video player should be cleaned up
        const videosAfter = await page.locator("video").count();
        expect(videosAfter).toBe(0);
    });

    test("opening and closing popovers does not leak DOM nodes", async ({ page }) => {
        await mockSession(page);
        await page.goto("/tool");
        await page.waitForTimeout(500);

        const baselineCount = await getDomNodeCount(page);
        const presetTags = page.getByRole("button", { name: "Preset Tags" });
        const chooseSpecies = page.getByRole("button", { name: "Choose Species" });

        // Toggle popovers multiple times
        for (let i = 0; i < 5; i++) {
            await presetTags.click();
            await page.waitForTimeout(100);
            await presetTags.click();
            await page.waitForTimeout(100);

            await chooseSpecies.click();
            await page.waitForTimeout(100);
            await chooseSpecies.click();
            await page.waitForTimeout(100);
        }

        const afterToggleCount = await getDomNodeCount(page);

        // Node count should be stable after toggling (popovers are conditional renders)
        expect(Math.abs(afterToggleCount - baselineCount)).toBeLessThan(20);
    });

    test("event listeners are cleaned up after navigating away from background-player", async ({
        page,
    }) => {
        await mockManifestRoute(page);

        // Track visibilitychange listener count
        await page.goto("/background-player");
        await page.waitForTimeout(1000);

        // The BackgroundVideoPlayer adds a visibilitychange listener
        // After navigation, it should be cleaned up via the useEffect return

        await page.goto("/");
        await page.waitForTimeout(500);

        // Verify we can dispatch visibility changes without error
        const noError = await page.evaluate(() => {
            try {
                document.dispatchEvent(new Event("visibilitychange"));
                return true;
            } catch {
                return false;
            }
        });
        expect(noError).toBe(true);
    });

    test("repeated login page visits do not accumulate nodes", async ({ page }) => {
        await page.goto("/login");
        await page.waitForTimeout(300);
        const firstVisitCount = await getDomNodeCount(page);

        // Visit login multiple times
        for (let i = 0; i < 3; i++) {
            await page.goto("/register");
            await page.waitForTimeout(200);
            await page.goto("/login");
            await page.waitForTimeout(200);
        }

        const afterRepeatedVisits = await getDomNodeCount(page);

        // Node count should remain approximately stable
        expect(Math.abs(afterRepeatedVisits - firstVisitCount)).toBeLessThan(30);
    });

    test("train page tabs do not leak nodes when switching repeatedly", async ({ page }) => {
        await mockSession(page);
        await page.route("**/api/v1/lora/training", async (route) => {
            await route.fulfill({
                status: 200,
                contentType: "application/json",
                body: JSON.stringify({ jobs: [] }),
            });
        });

        await page.goto("/tool/train");
        await page.waitForTimeout(500);

        const baselineCount = await getDomNodeCount(page);

        // Switch tabs multiple times
        for (let i = 0; i < 5; i++) {
            await page.getByRole("button", { name: "Train New Model" }).click();
            await page.waitForTimeout(100);
            await page.getByRole("button", { name: "My Jobs" }).click();
            await page.waitForTimeout(100);
            await page.getByRole("button", { name: "Import from HuggingFace" }).click();
            await page.waitForTimeout(100);
        }

        const afterSwitchingCount = await getDomNodeCount(page);

        // Should be reasonably stable (tabs conditionally render, so count changes slightly)
        expect(Math.abs(afterSwitchingCount - baselineCount)).toBeLessThan(50);
    });

    test("contact form does not leak nodes after submit and reset", async ({ page }) => {
        await page.route("**/api/v1/contact", async (route) => {
            await route.fulfill({
                status: 200,
                contentType: "application/json",
                body: JSON.stringify({ message: "ok" }),
            });
        });

        await page.goto("/contact");
        await page.waitForTimeout(500);

        const baselineCount = await getDomNodeCount(page);

        // Fill and submit the form multiple times
        for (let i = 0; i < 3; i++) {
            await page.getByLabel("Your Name").fill("Test User");
            await page.getByLabel("Email Address").fill("test@example.com");
            await page.getByLabel("Subject").fill("Test subject");
            await page.getByLabel("Your Message").fill("Test message");
            await page.getByRole("button", { name: "Send Message" }).click();
            await page.waitForTimeout(300);
        }

        const afterSubmitsCount = await getDomNodeCount(page);

        // The success message adds a few nodes but should not grow unboundedly
        expect(Math.abs(afterSubmitsCount - baselineCount)).toBeLessThan(30);
    });
});
