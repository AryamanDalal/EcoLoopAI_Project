import { expect, test } from "@playwright/test";
import { mockSession, toolCardLink } from "./helpers";

// The home page hero (src/app/page.tsx) is the only section#splash on the page.
const HERO_SECTION = "section#splash";

test.describe("Cross-device responsive layout", () => {
    test.describe("Mobile viewport (375x812)", () => {
        test.use({ viewport: { width: 375, height: 812 } });

        test("home page renders within mobile viewport without horizontal scroll", async ({
            page,
        }) => {
            await page.goto("/");

            const bodyWidth = await page.evaluate(() => document.body.scrollWidth);
            expect(bodyWidth).toBeLessThanOrEqual(375 + 1); // 1px tolerance
        });

        test("login form fits within mobile viewport", async ({ page }) => {
            await page.goto("/login");

            const form = page.locator("form");
            await expect(form).toBeVisible();

            const box = await form.boundingBox();
            expect(box).not.toBeNull();
            expect(box!.width).toBeLessThanOrEqual(375);
        });

        test("register form fits within mobile viewport", async ({ page }) => {
            await page.goto("/register");

            const form = page.locator("form");
            await expect(form).toBeVisible();

            const box = await form.boundingBox();
            expect(box).not.toBeNull();
            expect(box!.width).toBeLessThanOrEqual(375);
        });

        test("navigation bar is visible on mobile", async ({ page }) => {
            await page.goto("/");

            const nav = page.locator("nav[role='navigation']");
            await expect(nav).toBeVisible();
        });

        test("tool chat dock is positioned at the bottom on mobile", async ({ page }) => {
            await mockSession(page);
            await page.goto("/tool");

            const dock = page.locator(".dock-shadow");
            await expect(dock).toBeVisible();

            const box = await dock.boundingBox();
            expect(box).not.toBeNull();
            // Dock should be near the bottom of the viewport
            expect(box!.y + box!.height).toBeGreaterThan(700);
        });
    });

    test.describe("Tablet viewport (768x1024)", () => {
        test.use({ viewport: { width: 768, height: 1024 } });

        test("home page renders correctly at tablet size", async ({ page }) => {
            await page.goto("/");

            await expect(page.locator("h1#site-title")).toBeVisible();
            await expect(page.locator("h2#tagline")).toBeVisible();

            const bodyWidth = await page.evaluate(() => document.body.scrollWidth);
            expect(bodyWidth).toBeLessThanOrEqual(768 + 1);
        });

        test("tool landing page cards are visible at tablet size", async ({ page }) => {
            await mockSession(page);
            await page.goto("/tool/landing");

            await expect(toolCardLink(page, "Generate")).toBeVisible();
            await expect(toolCardLink(page, "Upload")).toBeVisible();
            await expect(toolCardLink(page, "Rate")).toBeVisible();
        });

        test("contact page form renders at tablet width", async ({ page }) => {
            await page.goto("/contact");

            const form = page.locator("form");
            await expect(form).toBeVisible();

            const box = await form.boundingBox();
            expect(box).not.toBeNull();
            expect(box!.width).toBeLessThanOrEqual(768);
        });
    });

    test.describe("Desktop viewport (1280x800)", () => {
        test.use({ viewport: { width: 1280, height: 800 } });

        test("home page hero section fills the viewport height", async ({ page }) => {
            await page.goto("/");

            const splash = page.locator(HERO_SECTION);
            await expect(splash).toBeVisible();

            const box = await splash.boundingBox();
            expect(box).not.toBeNull();
            // dvh should fill at least close to the viewport height
            expect(box!.height).toBeGreaterThanOrEqual(750);
        });

        test("navigation shows all links at desktop width", async ({ page }) => {
            await page.goto("/");

            await expect(page.getByRole("link", { name: "Go to Home", exact: true })).toBeVisible();
            await expect(page.getByRole("link", { name: "Go to Contact" })).toBeVisible();
            await expect(page.getByRole("link", { name: "Go to Background Player" })).toBeVisible();
        });

        test("tool landing page grid renders all three cards at desktop", async ({ page }) => {
            await mockSession(page);
            await page.goto("/tool/landing");

            await expect(toolCardLink(page, "Generate")).toBeVisible();
            await expect(toolCardLink(page, "Upload")).toBeVisible();
            await expect(toolCardLink(page, "Rate")).toBeVisible();
        });

        test("login form is centered and reasonably sized on desktop", async ({ page }) => {
            await page.goto("/login");

            const form = page.locator("form");
            await expect(form).toBeVisible();

            const box = await form.boundingBox();
            expect(box).not.toBeNull();
            // max-w-md is ~28rem = ~448px, so form should not exceed that plus padding
            expect(box!.width).toBeLessThanOrEqual(550);
            // Form should be horizontally centered (roughly)
            const centerX = box!.x + box!.width / 2;
            expect(Math.abs(centerX - 640)).toBeLessThan(100);
        });

        test("tool page chat area and dock both fit the desktop layout", async ({ page }) => {
            await mockSession(page);
            await page.goto("/tool");

            const dock = page.locator(".dock-shadow");
            await expect(dock).toBeVisible();

            const dockBox = await dock.boundingBox();
            expect(dockBox).not.toBeNull();
            // max-w-3xl is ~48rem = ~768px
            expect(dockBox!.width).toBeLessThanOrEqual(850);
        });
    });
});
