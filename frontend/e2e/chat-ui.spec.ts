import { expect, test } from "@playwright/test";
import { chatMessage, mockGenerate, mockSession, sendPromptAndWait } from "./helpers";

const EMPTY_STATE_TEXT = "Describe a whale scene below";
const LOADER_LABEL = "Sketching a whale while we generate your image";

test.describe("Chat UI", () => {
    test("Enter key submits the prompt", async ({ page }) => {
        await mockSession(page);
        await mockGenerate(page);
        await page.goto("/tool");

        const textarea = page.locator("textarea");
        await textarea.fill("a humpback whale breaching");
        await textarea.press("Enter");

        // The prompt should appear in the chat as a user message
        await expect(chatMessage(page, "a humpback whale breaching")).toBeVisible();
    });

    test("Shift+Enter inserts a newline instead of submitting", async ({ page }) => {
        await mockSession(page);
        await page.goto("/tool");

        const textarea = page.locator("textarea");
        await textarea.fill("line one");
        await textarea.press("Shift+Enter");
        await textarea.type("line two");

        const value = await textarea.inputValue();
        expect(value).toContain("line one");
        expect(value).toContain("line two");

        // No chat message should have been created yet
        const chatMessages = page.locator("[class*='rounded-2xl rounded-tr-sm']");
        await expect(chatMessages).toHaveCount(0);
    });

    test("submit button is disabled when prompt is empty", async ({ page }) => {
        await mockSession(page);
        await page.goto("/tool");

        const submitButton = page.getByRole("button", { name: "Submit prompt" });
        await expect(submitButton).toBeDisabled();
    });

    test("submit button is enabled when prompt has text", async ({ page }) => {
        await mockSession(page);
        await page.goto("/tool");

        const textarea = page.locator("textarea");
        await textarea.fill("generate a whale");

        const submitButton = page.getByRole("button", { name: "Submit prompt" });
        await expect(submitButton).toBeEnabled();
    });

    test("whale loading animation appears during generation", async ({ page }) => {
        await mockSession(page);
        await mockGenerate(page, { complete: false });
        await page.goto("/tool");

        const textarea = page.locator("textarea");
        await textarea.fill("a blue whale");
        await textarea.press("Enter");

        await expect(page.getByLabel(LOADER_LABEL)).toBeVisible();
        await expect(page.getByRole("button", { name: "Submit prompt" })).toBeDisabled();
    });

    test("generated image replaces the loading animation", async ({ page }) => {
        await mockSession(page);
        await mockGenerate(page);
        await page.goto("/tool");

        await sendPromptAndWait(page, "a blue whale");

        await expect(page.getByAltText("generated whale image")).toBeVisible();
        await expect(page.getByLabel(LOADER_LABEL)).toHaveCount(0);
    });

    test("Preset Tags popover toggles on button click", async ({ page }) => {
        await mockSession(page);
        await page.goto("/tool");

        const presetTags = page.getByRole("button", { name: "Preset Tags" });

        // Tags popover should not be visible initially
        await expect(page.locator("#tags-popover")).not.toBeVisible();

        // Click to open
        await presetTags.click();
        await expect(page.locator("#tags-popover")).toBeVisible();

        // Click again to close
        await presetTags.click();
        await expect(page.locator("#tags-popover")).not.toBeVisible();
    });

    test("Choose Species popover toggles on button click", async ({ page }) => {
        await mockSession(page);
        await page.goto("/tool");

        const chooseSpecies = page.getByRole("button", { name: "Choose Species" });

        await expect(page.locator("#species-popover")).not.toBeVisible();

        await chooseSpecies.click();
        await expect(page.locator("#species-popover")).toBeVisible();

        // Should show toothed and baleen categories
        await expect(page.getByText("Toothed Whales")).toBeVisible();
        await expect(page.getByText("Baleen Whales")).toBeVisible();

        await chooseSpecies.click();
        await expect(page.locator("#species-popover")).not.toBeVisible();
    });

    test("selecting a tag updates the tag button to pressed state", async ({ page }) => {
        await mockSession(page);
        await page.goto("/tool");

        await page.getByRole("button", { name: "Preset Tags" }).click();

        const tagButton = page.locator("button[aria-label='Toggle tag top-down']");
        await expect(tagButton).toHaveAttribute("aria-pressed", "false");

        await tagButton.click();
        await expect(tagButton).toHaveAttribute("aria-pressed", "true");

        // Clicking again deselects it
        await tagButton.click();
        await expect(tagButton).toHaveAttribute("aria-pressed", "false");
    });

    test("auto-scroll brings new messages into view", async ({ page }) => {
        await mockSession(page);
        await mockGenerate(page);
        await page.goto("/tool");

        // Send several messages, each after the previous generation finished
        for (let i = 0; i < 3; i++) {
            await sendPromptAndWait(page, `whale message number ${i + 1}`);
        }

        // The newest entry (the third generated image) should be auto-scrolled into view
        const images = page.getByAltText("generated whale image");
        await expect(images).toHaveCount(3);
        await expect(images.last()).toBeInViewport();
        await expect(chatMessage(page, "whale message number 1")).not.toBeInViewport();
    });

    test("empty chat shows placeholder instruction text", async ({ page }) => {
        await mockSession(page);
        await page.goto("/tool");

        await expect(page.getByText(EMPTY_STATE_TEXT)).toBeVisible();
    });

    test("placeholder text disappears after sending first message", async ({ page }) => {
        await mockSession(page);
        await mockGenerate(page);
        await page.goto("/tool");

        await expect(page.getByText(EMPTY_STATE_TEXT)).toBeVisible();

        const textarea = page.locator("textarea");
        await textarea.fill("hello whale");
        await textarea.press("Enter");

        await expect(page.getByText(EMPTY_STATE_TEXT)).not.toBeVisible();
    });

    test("generation error is displayed in the chat", async ({ page }) => {
        await mockSession(page);
        await page.route("**/api/v1/images/generate", async (route) => {
            await route.fulfill({
                status: 500,
                contentType: "application/json",
                body: JSON.stringify({ detail: "GPU overloaded" }),
            });
        });

        await page.goto("/tool");

        const textarea = page.locator("textarea");
        await textarea.fill("a sperm whale");
        await textarea.press("Enter");

        await expect(page.getByText(/Error:/)).toBeVisible();
        await expect(page.getByText(/GPU overloaded/)).toBeVisible();
    });

    test("textarea placeholder reflects selected species", async ({ page }) => {
        await mockSession(page);
        await page.goto("/tool");

        const textarea = page.locator("textarea");

        // Default placeholder should contain "whale"
        await expect(textarea).toHaveAttribute("placeholder", /whale/i);
    });

    test("opening one popover closes the other", async ({ page }) => {
        await mockSession(page);
        await page.goto("/tool");

        // Open tags
        await page.getByRole("button", { name: "Preset Tags" }).click();
        await expect(page.locator("#tags-popover")).toBeVisible();

        // Open species - tags should close
        await page.getByRole("button", { name: "Choose Species" }).click();
        await expect(page.locator("#species-popover")).toBeVisible();
        await expect(page.locator("#tags-popover")).not.toBeVisible();
    });
});
