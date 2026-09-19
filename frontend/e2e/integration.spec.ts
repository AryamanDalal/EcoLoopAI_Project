import { expect, test, type Page } from "@playwright/test";
import { BASE_URL, chatMessage, mockGenerate, setAuthToken, toolCardLink } from "./helpers";

const newUserSession = {
    user_id: "f47ac10b-58cc-4372-a567-0e02b2c3d479",
    email: "newuser@ecoloop.ai",
    role: "user",
    auth_source: "local",
};

const newUserProfile = {
    id: newUserSession.user_id,
    email: newUserSession.email,
    display_name: "Marine Observer",
    username: "marine_observer",
    organization: "Ocean Research Lab",
    bio: "Studying cetacean migration patterns",
    role: "user",
    email_status: "verified",
    admin_approval: "approved",
    created_at: "2026-03-12T12:00:00Z",
};

async function mockAuthenticatedSession(page: Page) {
    await setAuthToken(page, "integration-token");
    await page.route("**/api/v1/auth/me", async (route) => {
        await route.fulfill({
            status: 200,
            contentType: "application/json",
            body: JSON.stringify(newUserSession),
        });
    });
}

test.describe("Integration: full new-user journey", () => {
    test("home page loads with hero section and navigation", async ({ page }) => {
        await page.goto("/");

        await expect(page.locator("h1#site-title")).toBeVisible();
        await expect(page.locator("h2#tagline")).toContainText("Whalewatching reimagined");
        await expect(page.locator("nav[role='navigation']")).toBeVisible();
    });

    test("home to register navigation", async ({ page }) => {
        await page.goto("/");

        await page.getByRole("link", { name: "Go to Register" }).click();
        await expect(page).toHaveURL("/register");
        await expect(page.getByText("Create your account")).toBeVisible();
    });

    test("register a new account", async ({ page }) => {
        await page.route("**/api/v1/users/register", async (route) => {
            const payload = route.request().postDataJSON() as Record<string, string>;
            await route.fulfill({
                status: 201,
                contentType: "application/json",
                body: JSON.stringify({
                    id: newUserSession.user_id,
                    email: payload.email,
                    display_name: payload.display_name,
                    role: "user",
                    email_status: "pending",
                    admin_approval: "pending",
                    created_at: "2026-03-12T12:00:00Z",
                }),
            });
        });

        await page.goto("/register");
        await page.getByLabel("Display name").fill("Marine Observer");
        await page.getByLabel("Email address").fill("newuser@ecoloop.ai");
        await page.getByLabel(/^Password$/).fill("ocean-deep-123");
        await page.getByLabel("Confirm password").fill("ocean-deep-123");
        await page.getByRole("button", { name: "Create account" }).click();

        await expect(
            page.getByText("Account created! Check your email for a verification link.")
        ).toBeVisible();
    });

    test("login after registration", async ({ page }) => {
        await page.route("**/api/v1/auth/login", async (route) => {
            await route.fulfill({
                status: 200,
                contentType: "application/json",
                body: JSON.stringify({
                    access_token: "integration-token",
                    token_type: "bearer",
                    ...newUserSession,
                }),
            });
        });
        await page.route("**/api/v1/auth/me", async (route) => {
            await route.fulfill({
                status: 200,
                contentType: "application/json",
                body: JSON.stringify(newUserSession),
            });
        });

        await page.goto("/login?redirect=%2Ftool%2Flanding");
        await page.getByLabel("Email address").fill("newuser@ecoloop.ai");
        await page.getByLabel("Password").fill("ocean-deep-123");
        await page.getByRole("button", { name: "Sign in" }).click();

        await expect(page).toHaveURL("/tool/landing", { timeout: 10_000 });
    });

    test("tool landing page shows all tool cards", async ({ page }) => {
        await mockAuthenticatedSession(page);
        await page.goto("/tool/landing");

        await expect(page.getByText("Dive In.")).toBeVisible();
        await expect(toolCardLink(page, "Generate")).toBeVisible();
        await expect(toolCardLink(page, "Upload")).toBeVisible();
        await expect(toolCardLink(page, "Rate")).toBeVisible();
    });

    test("navigate from landing to generate tool and send a prompt", async ({ page }) => {
        await mockAuthenticatedSession(page);
        await mockGenerate(page);

        await page.goto("/tool/landing");
        await toolCardLink(page, "Generate").click();
        await expect(page).toHaveURL("/tool");

        const textarea = page.locator("textarea");
        await textarea.fill("a humpback whale with her calf");
        await textarea.press("Enter");

        await expect(chatMessage(page, "a humpback whale with her calf")).toBeVisible();
    });

    test("upload flow from tool landing", async ({ page }) => {
        await mockAuthenticatedSession(page);
        await page.route("**/api/v1/uploads", async (route) => {
            await route.fulfill({
                status: 200,
                contentType: "application/json",
                body: JSON.stringify({
                    image_id: "0d1fbd43-f75d-4d2d-b41a-d80c7b8acb06",
                    public_url: `${BASE_URL}/hero/hero1.JPG`,
                    status: "clip_passed",
                    clip_score: 0.88,
                    message: "Upload stored successfully and passed CLIP moderation.",
                }),
            });
        });

        await page.goto("/tool/upload");

        await page.locator("input[type=file]").setInputFiles({
            name: "ocean.jpg",
            mimeType: "image/jpeg",
            buffer: Buffer.from("fake image bytes"),
        });
        await page.getByRole("button", { name: "Submit upload" }).click();

        await expect(page.getByText("Upload accepted")).toBeVisible();
        await expect(page.getByText("CLIP score: 0.880")).toBeVisible();
    });

    test("rating flow with mocked species images", async ({ page }) => {
        await mockAuthenticatedSession(page);
        let ratingSubmitted = false;

        await page.route("**/api/v1/images/species?**", async (route) => {
            await route.fulfill({
                status: 200,
                contentType: "application/json",
                body: JSON.stringify({
                    images: [
                        {
                            id: "whale-img-1",
                            url: `${BASE_URL}/hero/hero1.JPG`,
                            description: null,
                            created_at: "2026-03-12T12:00:00Z",
                        },
                    ],
                    total: 1,
                }),
            });
        });
        await page.route("**/api/v1/ratings", async (route) => {
            ratingSubmitted = true;
            await route.fulfill({
                status: 200,
                contentType: "application/json",
                body: JSON.stringify({
                    image_id: "whale-img-1",
                    rating_value: 5,
                    average_human_rating: 4.5,
                    total_ratings: 10,
                }),
            });
        });

        await page.goto("/tool/rating");

        // Wait for images to load and click 5 stars
        await page.waitForTimeout(1000);
        await page.locator("button[aria-label='5 stars']").first().click({ force: true });

        await expect.poll(() => ratingSubmitted).toBe(true);
    });

    test("profile page shows user information", async ({ page }) => {
        await mockAuthenticatedSession(page);
        await page.route("**/api/v1/users/profile", async (route) => {
            await route.fulfill({
                status: 200,
                contentType: "application/json",
                body: JSON.stringify(newUserProfile),
            });
        });

        await page.goto("/profile");

        await expect(page.getByText("Marine Observer")).toBeVisible();
        await expect(page.getByText("marine_observer")).toBeVisible();
    });

    test("profile edit round-trip", async ({ page }) => {
        await mockAuthenticatedSession(page);
        let profile = { ...newUserProfile };

        await page.route("**/api/v1/users/profile", async (route) => {
            if (route.request().method() === "GET") {
                await route.fulfill({
                    status: 200,
                    contentType: "application/json",
                    body: JSON.stringify(profile),
                });
                return;
            }

            const payload = route.request().postDataJSON() as Record<string, string | null>;
            profile = { ...profile, ...payload };
            await route.fulfill({
                status: 200,
                contentType: "application/json",
                body: JSON.stringify(profile),
            });
        });

        await page.goto("/profile");
        await expect(page.getByText("Marine Observer")).toBeVisible();

        await page.getByRole("button", { name: "Edit Profile" }).click();
        await page.getByLabel("Username").fill("whale_watcher_2026");
        await page.getByRole("button", { name: "Save changes" }).click();

        await expect(page.getByText("Profile updated successfully.")).toBeVisible();
        await expect(page.getByText("whale_watcher_2026")).toBeVisible();
    });

    test("contact form submission from authenticated user", async ({ page }) => {
        await mockAuthenticatedSession(page);
        let contactPayload: Record<string, string> | null = null;

        await page.route("**/api/v1/contact", async (route) => {
            contactPayload = route.request().postDataJSON() as Record<string, string>;
            await route.fulfill({
                status: 200,
                contentType: "application/json",
                body: JSON.stringify({ message: "ok" }),
            });
        });

        await page.goto("/contact");

        await page.getByLabel("Your Name").fill("Marine Observer");
        await page.getByLabel("Email Address").fill("newuser@ecoloop.ai");
        await page.getByLabel("Subject").fill("Feature request: Dolphin species");
        await page
            .getByLabel("Your Message")
            .fill("It would be great to add dolphin species to the generator!");

        await page.getByRole("button", { name: "Send Message" }).click();

        await expect(
            page.getByText("Thanks for reaching out! We'll respond shortly.")
        ).toBeVisible();

        expect(contactPayload).not.toBeNull();
        expect(contactPayload!.name).toBe("Marine Observer");
        expect(contactPayload!.subject).toBe("Feature request: Dolphin species");
    });

    test("train page loads with tabs for authenticated user", async ({ page }) => {
        await mockAuthenticatedSession(page);
        await page.route("**/api/v1/lora/training", async (route) => {
            await route.fulfill({
                status: 200,
                contentType: "application/json",
                body: JSON.stringify({
                    jobs: [
                        {
                            id: "job-integration-1",
                            model_name: "Minke Whale LoRA",
                            trigger_word: "minke-loop",
                            model_type: "sdxl",
                            status: "completed",
                            created_at: "2026-03-11T10:00:00Z",
                            completed_at: "2026-03-11T12:00:00Z",
                            error_message: null,
                        },
                    ],
                }),
            });
        });

        await page.goto("/tool/train");

        await expect(page.getByText("Train Custom Models")).toBeVisible();

        // Check tabs
        await expect(page.getByRole("button", { name: "Import from HuggingFace" })).toBeVisible();
        await expect(page.getByRole("button", { name: "Train New Model" })).toBeVisible();
        await expect(page.getByRole("button", { name: "My Jobs" })).toBeVisible();

        // Switch to jobs tab and see the completed job
        await page.getByRole("button", { name: "My Jobs" }).click();
        await expect(page.getByText("Minke Whale LoRA")).toBeVisible();
    });

    test("full journey: home to register to login to landing to generate", async ({ page }) => {
        // 1. Start at home
        await page.goto("/");
        await expect(page.locator("h1#site-title")).toBeVisible();

        // 2. Navigate to register
        await page.getByRole("link", { name: "Go to Register" }).click();
        await expect(page).toHaveURL("/register");

        // 3. Register
        await page.route("**/api/v1/users/register", async (route) => {
            await route.fulfill({
                status: 201,
                contentType: "application/json",
                body: JSON.stringify({
                    id: newUserSession.user_id,
                    email: "journey@ecoloop.ai",
                    display_name: "Journey User",
                    role: "user",
                    email_status: "pending",
                    admin_approval: "pending",
                    created_at: "2026-03-12T12:00:00Z",
                }),
            });
        });

        await page.getByLabel("Display name").fill("Journey User");
        await page.getByLabel("Email address").fill("journey@ecoloop.ai");
        await page.getByLabel(/^Password$/).fill("journey-pass-123");
        await page.getByLabel("Confirm password").fill("journey-pass-123");
        await page.getByRole("button", { name: "Create account" }).click();

        await expect(
            page.getByText("Account created! Check your email for a verification link.")
        ).toBeVisible();

        // 4. Go to login (the register page's link carries no redirect target)
        await page.getByRole("link", { name: "Sign in" }).click();
        await expect(page).toHaveURL(/\/login/);

        // 5. Login
        await page.route("**/api/v1/auth/login", async (route) => {
            await route.fulfill({
                status: 200,
                contentType: "application/json",
                body: JSON.stringify({
                    access_token: "journey-token",
                    token_type: "bearer",
                    ...newUserSession,
                    email: "journey@ecoloop.ai",
                }),
            });
        });
        await page.route("**/api/v1/auth/me", async (route) => {
            await route.fulfill({
                status: 200,
                contentType: "application/json",
                body: JSON.stringify({ ...newUserSession, email: "journey@ecoloop.ai" }),
            });
        });

        await page.getByLabel("Email address").fill("journey@ecoloop.ai");
        await page.getByLabel("Password").fill("journey-pass-123");
        await page.getByRole("button", { name: "Sign in" }).click();

        // Without a redirect parameter a login lands on the home page, now authenticated
        await expect(page).toHaveURL("/", { timeout: 10_000 });
        await expect(page.getByRole("link", { name: "Go to Profile" })).toBeVisible();

        // 6. The home CTA takes an authenticated user straight to the tool landing
        await page.getByRole("button", { name: "Click here to get started!" }).click();
        await expect(page).toHaveURL(/\/tool\/landing/, { timeout: 10_000 });
        await expect(page.getByText("Dive In.")).toBeVisible();
        await expect(toolCardLink(page, "Generate")).toBeVisible();

        // 7. Go to generate tool
        await mockGenerate(page);

        await toolCardLink(page, "Generate").click();
        await expect(page).toHaveURL("/tool");

        // 8. Generate an image
        const textarea = page.locator("textarea");
        await textarea.fill("a right whale in the Atlantic");
        await textarea.press("Enter");

        await expect(chatMessage(page, "a right whale in the Atlantic")).toBeVisible();
    });

    test("authenticated nav shows profile link and logout button", async ({ page }) => {
        await mockAuthenticatedSession(page);

        await page.goto("/");

        await expect(page.getByRole("link", { name: "Go to Profile" })).toBeVisible();
        await expect(page.getByRole("button", { name: "Logout" })).toBeVisible();
    });

    test("unauthenticated nav shows login and register links", async ({ page }) => {
        await page.route("**/api/v1/auth/me", async (route) => {
            await route.fulfill({ status: 401, contentType: "application/json", body: "{}" });
        });

        await page.goto("/");
        await page.waitForTimeout(500);

        await expect(page.getByRole("link", { name: "Go to Login" })).toBeVisible();
        await expect(page.getByRole("link", { name: "Go to Register" })).toBeVisible();
    });
});
