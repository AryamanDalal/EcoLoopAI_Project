// Shared fixtures for the Playwright suite. No backend runs during e2e: every helper
// here stubs the API with page.route() or seeds browser state, so each spec drives
// the real UI against deterministic responses. BASE_URL mirrors the baseURL and
// webServer port in playwright.config.ts; Playwright only collects *.spec.ts files,
// so this module is never run as a test itself.

import { expect, type Page } from "@playwright/test";
import type { Manifest } from "../src/lib/streaming/types";

export const AUTH_TOKEN_KEY = "ecoloop_auth_token";
export const BASE_URL = "http://127.0.0.1:3100";

export const localSession = {
    user_id: "ad3a74fa-cae2-4110-a25f-78094065d7f2",
    email: "researcher@ecoloop.ai",
    role: "user",
    auth_source: "local",
};

export const toolSession = {
    user_id: "155f77ff-b1f2-40d4-9b7d-d37884f04b8d",
    email: "toolresearcher@ecoloop.ai",
    role: "researcher",
    auth_source: "local",
};

export async function setAuthToken(page: Page, token = "test-token") {
    await page.addInitScript(
        ({ key, value }) => {
            window.localStorage.setItem(key, value);
        },
        { key: AUTH_TOKEN_KEY, value: token }
    );
}

// Seeds a bearer token and answers /auth/me with `session`. The authenticated SSE
// stream is answered with 404 so the generation hook falls back to status polling
// deterministically instead of depending on how the Next server proxies /api/v1.
export async function mockSession(page: Page, session = localSession) {
    await setAuthToken(page);
    await page.route("**/api/v1/auth/me", async (route) => {
        await route.fulfill({
            status: 200,
            contentType: "application/json",
            body: JSON.stringify(session),
        });
    });
    await page.route("**/api/v1/sse/events", async (route) => {
        await route.fulfill({
            status: 404,
            contentType: "application/json",
            body: JSON.stringify({ detail: "SSE disabled in e2e" }),
        });
    });
}

export const GENERATION_ID = "5b9f2c1e-0d4a-4c1b-9a7e-2f6d8c3b1a90";
export const GENERATED_IMAGE_URL = "/hero/hero1.JPG";

// POST /images/generate returns {generation_id, status: "started"}; the page then
// polls GET /images/generation/{id}/status (every 3 s while SSE is down) until it
// reports "completed" or "failed". With `complete: false` the status stays
// "started", which keeps the loading state on screen for as long as a test needs.
export async function mockGenerate(page: Page, options: { complete?: boolean } = {}) {
    const { complete = true } = options;

    await page.route("**/api/v1/images/generate", async (route) => {
        await route.fulfill({
            status: 200,
            contentType: "application/json",
            body: JSON.stringify({ generation_id: GENERATION_ID, status: "started" }),
        });
    });
    await page.route("**/api/v1/images/generation/*/status", async (route) => {
        const body: Record<string, string> = { generation_id: GENERATION_ID, status: "started" };
        if (complete) {
            body.status = "completed";
            body.image_url = GENERATED_IMAGE_URL;
            body.image_id = "0d1fbd43-f75d-4d2d-b41a-d80c7b8acb06";
        }
        await route.fulfill({
            status: 200,
            contentType: "application/json",
            body: JSON.stringify(body),
        });
    });
}

// The tool page's <main> carries aria-busy while a generation is in flight.
export function toolMain(page: Page) {
    return page.locator("main[aria-labelledby='tool-title']");
}

// A submitted prompt is echoed as a chat bubble; the textarea keeps its value, so
// plain getByText(text) would match both.
export function chatMessage(page: Page, text: string) {
    return page.locator("p").filter({ hasText: text });
}

// Submits a prompt from the chat dock and waits until the generation has finished
// (aria-busy back to "false"), so successive prompts are not dropped while busy.
export async function sendPromptAndWait(page: Page, text: string) {
    const textarea = page.locator("textarea");
    await textarea.fill(text);
    await textarea.press("Enter");
    await expect(chatMessage(page, text)).toBeVisible();
    await expect(toolMain(page)).toHaveAttribute("aria-busy", "false", { timeout: 15_000 });
}

// Tool landing cards are links named "<Label> — <popup>".
export function toolCardLink(page: Page, label: "Generate" | "Upload" | "Rate") {
    return page.getByRole("link", { name: new RegExp(`^${label} —`) });
}

// Background player: the page builds the manifest URL from NEXT_PUBLIC_VIDEO_CDN_BASE_URL,
// so the glob matches any origin. The mock manifest points segments at a local path
// whose requests are held open (never fulfilled): the player stays in its loading state
// with both <video> elements mounted and nothing ever reaches the network.
export const MANIFEST_URL = "**/video/manifest.json";
export const MOCK_SEGMENT_PATH = "e2e-video-segments";

export const mockManifest: Manifest = {
    base_url: `${BASE_URL}/${MOCK_SEGMENT_PATH}`,
    videos: [
        {
            id: "clip-01",
            filename: "clip-01.mp4",
            duration_seconds: 60,
            index_file: "clip-01.json",
        },
        {
            id: "clip-02",
            filename: "clip-02.mp4",
            duration_seconds: 45,
            index_file: "clip-02.json",
        },
    ],
};

export async function mockManifestRoute(page: Page, manifest: Manifest = mockManifest) {
    await page.route(`**/${MOCK_SEGMENT_PATH}/**`, () => {
        // Intentionally left pending; see the comment above.
    });
    await page.route(MANIFEST_URL, async (route) => {
        await route.fulfill({
            status: 200,
            contentType: "application/json",
            body: JSON.stringify(manifest),
        });
    });
}
