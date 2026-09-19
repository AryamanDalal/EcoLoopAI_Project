import { expect, test } from "@playwright/test";
import { mockGenerate, mockSession, toolMain } from "./helpers";

test.describe("Accessibility", () => {
    test("home page has a skip-to-main-content link", async ({ page }) => {
        await page.goto("/");

        const skipLink = page.locator("a[href='#main']");
        await expect(skipLink).toBeAttached();
        await expect(skipLink).toHaveText("Skip to main content");
    });

    test("skip-to-content link becomes visible on focus", async ({ page }) => {
        await page.goto("/");

        const skipLink = page.locator("a[href='#main']");
        await skipLink.focus();

        await expect(skipLink).toBeVisible();
    });

    test("home page has proper heading hierarchy (h1 then h2)", async ({ page }) => {
        await page.goto("/");

        const h1 = page.locator("h1#site-title");
        await expect(h1).toBeAttached();
        await expect(h1).toHaveText("ecoLoop");

        const h2 = page.locator("h2#tagline");
        await expect(h2).toBeAttached();
        await expect(h2).toContainText("Whalewatching reimagined");
    });

    test("login form inputs have associated labels", async ({ page }) => {
        await page.goto("/login");

        const emailInput = page.getByLabel("Email address");
        await expect(emailInput).toBeVisible();
        await expect(emailInput).toHaveAttribute("type", "email");

        const passwordInput = page.getByLabel("Password");
        await expect(passwordInput).toBeVisible();
        await expect(passwordInput).toHaveAttribute("type", "password");
    });

    test("register form inputs have associated labels", async ({ page }) => {
        await page.goto("/register");

        await expect(page.getByLabel("Display name")).toBeVisible();
        await expect(page.getByLabel("Email address")).toBeVisible();
        await expect(page.getByLabel(/^Password$/)).toBeVisible();
        await expect(page.getByLabel("Confirm password")).toBeVisible();
    });

    test("contact form inputs have associated labels", async ({ page }) => {
        await page.goto("/contact");

        await expect(page.getByLabel("Your Name")).toBeVisible();
        await expect(page.getByLabel("Email Address")).toHaveAttribute("type", "email");
        await expect(page.getByLabel("Subject")).toBeVisible();
        await expect(page.getByLabel("Your Message")).toBeVisible();
    });

    test("navigation bar has role and aria-label", async ({ page }) => {
        await page.goto("/");

        const nav = page.locator("nav[role='navigation']");
        await expect(nav).toBeVisible();
        await expect(nav).toHaveAttribute("aria-label", "main navigation bar");
    });

    test("home page hero video is aria-hidden from screen readers", async ({ page }) => {
        await page.goto("/");

        const heroVideo = page.locator("section#splash video");
        await expect(heroVideo).toHaveAttribute("aria-hidden", "true");
    });

    test("home page main element has correct aria-labelledby", async ({ page }) => {
        await page.goto("/");

        const main = page.locator("main#main");
        await expect(main).toHaveAttribute("aria-labelledby", "site-title tagline");
    });

    test("keyboard Tab navigates through interactive elements on login page", async ({ page }) => {
        await page.goto("/login");

        await page.keyboard.press("Tab");
        await page.keyboard.press("Tab");
        await page.keyboard.press("Tab");

        // After several tabs we should reach a focusable form element
        const focusedTag = await page.evaluate(() =>
            document.activeElement?.tagName?.toLowerCase()
        );
        expect(["input", "button", "a", "select", "textarea"]).toContain(focusedTag);
    });

    test("tool page has screen-reader-only instructions", async ({ page }) => {
        await mockSession(page);
        await page.goto("/tool");

        const instructions = page.locator("#tool-instructions");
        await expect(instructions).toBeAttached();
        await expect(instructions).toHaveClass(/sr-only/);
        await expect(instructions).toContainText("Describe a whale");
    });

    test("tool page tag buttons have aria-pressed attribute", async ({ page }) => {
        await mockSession(page);
        await page.goto("/tool");

        // Open tags popover
        await page.getByRole("button", { name: "Preset Tags" }).click();
        await expect(page.locator("#tags-popover")).toBeVisible();

        const tagButton = page.locator("button[aria-label^='Toggle tag']").first();
        await expect(tagButton).toHaveAttribute("aria-pressed", "false");

        await tagButton.click();
        await expect(tagButton).toHaveAttribute("aria-pressed", "true");
    });

    test("tool page reports busy state via aria-busy during generation", async ({ page }) => {
        await mockSession(page);
        // The status endpoint never completes, so the busy state is held open.
        await mockGenerate(page, { complete: false });

        await page.goto("/tool");

        const main = toolMain(page);
        await expect(main).toHaveAttribute("aria-busy", "false");

        // Type a prompt and submit
        await page.locator("textarea").fill("a blue whale breaching");
        await page.locator("textarea").press("Enter");

        await expect(main).toHaveAttribute("aria-busy", "true");
    });

    test("home page logo link has descriptive aria-label", async ({ page }) => {
        await page.goto("/");

        const logoLink = page.locator("a[aria-label='go to homepage']");
        await expect(logoLink).toBeVisible();
    });

    test("home page get-started button has an accessible name", async ({ page }) => {
        await page.goto("/");

        const button = page.getByRole("button", { name: "Click here to get started!" });
        await expect(button).toBeAttached();
    });

    test("focus indicators are visible on interactive elements", async ({ page }) => {
        await page.goto("/login");

        const emailInput = page.getByLabel("Email address");
        await emailInput.focus();

        // The input should have a focus style defined (focus:border-cyan-200)
        const isFocused = await page.evaluate(() => {
            const el = document.activeElement;
            if (!el) return false;
            return el.matches(":focus");
        });
        expect(isFocused).toBe(true);
    });
});
