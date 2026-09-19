import { expect, test } from "@playwright/test";
import { BASE_URL, localSession, mockManifestRoute, mockSession, toolSession } from "./helpers";

test("redirects unauthenticated users away from protected routes", async ({ page }) => {
    await page.goto("/tool/landing");
    await expect(page).toHaveURL(/\/login\?redirect=%2Ftool%2Flanding/);
});

test("register flow submits confirm password and shows success state", async ({ page }) => {
    await page.route("**/api/v1/users/register", async (route) => {
        const payload = route.request().postDataJSON() as Record<string, string>;
        expect(payload.confirm_password).toBe("super-secret-password");

        await route.fulfill({
            status: 201,
            contentType: "application/json",
            body: JSON.stringify({
                id: localSession.user_id,
                email: payload.email,
                display_name: payload.display_name,
                username: null,
                organization: null,
                bio: null,
                role: "user",
                email_status: "pending",
                admin_approval: "pending",
                created_at: "2026-03-12T12:00:00Z",
            }),
        });
    });

    await page.goto("/register");
    await page.getByLabel("Display name").fill("River Watcher");
    await page.getByLabel("Email address").fill("river@ecoloop.ai");
    await page.getByLabel(/^Password$/).fill("super-secret-password");
    await page.getByLabel("Confirm password").fill("super-secret-password");
    await page.getByRole("button", { name: "Create account" }).click();

    await expect(
        page.getByText("Account created! Check your email for a verification link.")
    ).toBeVisible();
});

test("login redirects into a protected tool route", async ({ page }) => {
    await page.route("**/api/v1/auth/login", async (route) => {
        await route.fulfill({
            status: 200,
            contentType: "application/json",
            body: JSON.stringify({
                access_token: "tool-session-token",
                token_type: "bearer",
                ...toolSession,
            }),
        });
    });
    await page.route("**/api/v1/auth/me", async (route) => {
        await route.fulfill({
            status: 200,
            contentType: "application/json",
            body: JSON.stringify(toolSession),
        });
    });

    await page.goto("/login?redirect=%2Ftool%2Flanding");
    await page.getByLabel("Email address").fill(toolSession.email);
    await page.getByLabel("Password").fill("super-secret-password");
    await page.getByRole("button", { name: "Sign in" }).click();

    await expect(page).toHaveURL("/tool/landing", { timeout: 10_000 });
    await expect(page.getByText("Dive In.")).toBeVisible();
});

test("local-user login redirects into profile", async ({ page }) => {
    await page.route("**/api/v1/auth/login", async (route) => {
        const payload = route.request().postDataJSON() as Record<string, string>;
        expect(payload.email).toBe(localSession.email);

        await route.fulfill({
            status: 200,
            contentType: "application/json",
            body: JSON.stringify({
                access_token: "local-token",
                token_type: "bearer",
                ...localSession,
            }),
        });
    });
    await page.route("**/api/v1/auth/me", async (route) => {
        await route.fulfill({
            status: 200,
            contentType: "application/json",
            body: JSON.stringify(localSession),
        });
    });

    await page.goto("/login?redirect=%2Fprofile");
    await page.getByLabel("Email address").fill(localSession.email);
    await page.getByLabel("Password").fill("super-secret-password");
    await page.getByRole("button", { name: "Sign in" }).click();

    await expect(page).toHaveURL("/profile", { timeout: 10_000 });
});

test("profile edits round-trip through the shared API client", async ({ page }) => {
    await mockSession(page);
    let profile = {
        id: localSession.user_id,
        email: localSession.email,
        display_name: "EcoLoop User",
        username: "ecouser",
        organization: "EcoLoop",
        bio: "Marine robotics researcher",
        role: "user",
        email_status: "verified",
        admin_approval: "approved",
        created_at: "2026-03-12T12:00:00Z",
    };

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
        profile = {
            ...profile,
            ...payload,
        };
        await route.fulfill({
            status: 200,
            contentType: "application/json",
            body: JSON.stringify(profile),
        });
    });

    await page.goto("/profile");
    await expect(page.getByText("EcoLoop User")).toBeVisible();
    await page.getByRole("button", { name: "Edit Profile" }).click();
    await page.getByLabel("Username").fill("updated-user");
    await page.getByRole("button", { name: "Save changes" }).click();

    await expect(page.getByText("Profile updated successfully.")).toBeVisible();
    await expect(page.getByText("updated-user")).toBeVisible();
});

test("tool landing loads for authenticated users", async ({ page }) => {
    await mockSession(page);

    await page.goto("/tool/landing");

    await expect(page.getByText("Dive In.")).toBeVisible();
    await expect(page.getByRole("link", { name: "Go to Background Player" })).toBeVisible();
});

test("upload flow shows moderation results", async ({ page }) => {
    await mockSession(page);
    await page.route("**/api/v1/uploads", async (route) => {
        await route.fulfill({
            status: 200,
            contentType: "application/json",
            body: JSON.stringify({
                image_id: "0d1fbd43-f75d-4d2d-b41a-d80c7b8acb06",
                public_url: `${BASE_URL}/hero/hero1.JPG`,
                status: "clip_passed",
                clip_score: 0.91,
                message: "Upload stored successfully and passed CLIP moderation.",
            }),
        });
    });

    await page.goto("/tool/upload");
    await page.locator("input[type=file]").setInputFiles({
        name: "whale.jpg",
        mimeType: "image/jpeg",
        buffer: Buffer.from("fake image bytes"),
    });
    await page.getByRole("button", { name: "Submit upload" }).click();

    await expect(page.getByText("Upload accepted")).toBeVisible();
    await expect(page.getByText("CLIP score: 0.910")).toBeVisible();
});

test("rating flow submits backend ratings for real images", async ({ page }) => {
    await mockSession(page);
    let submitCount = 0;

    await page.route("**/api/v1/images/species?**", async (route) => {
        const speciesName =
            new URL(route.request().url()).searchParams.get("species_name") || "Whale";
        const id = speciesName.toLowerCase().replaceAll(/[^a-z0-9]+/g, "-");

        await route.fulfill({
            status: 200,
            contentType: "application/json",
            body: JSON.stringify({
                images: [
                    {
                        id,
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
        submitCount += 1;
        await route.fulfill({
            status: 200,
            contentType: "application/json",
            body: JSON.stringify({
                image_id: "humpback-whale",
                rating_value: 4,
                average_human_rating: 4.2,
                total_ratings: 5,
            }),
        });
    });

    await page.goto("/tool/rating");
    await expect(page.getByAltText("Humpback Whale").first()).toBeVisible();
    await page.locator("button[aria-label='4 stars']").first().click({ force: true });

    await expect.poll(() => submitCount).toBe(1);
});

test("train page renders the jobs tab with mocked jobs", async ({ page }) => {
    await mockSession(page);
    await page.route("**/api/v1/lora/training", async (route) => {
        await route.fulfill({
            status: 200,
            contentType: "application/json",
            body: JSON.stringify({
                jobs: [
                    {
                        id: "job-1",
                        model_name: "Humpback Flux",
                        trigger_word: "hump-loop",
                        model_type: "flux",
                        status: "processing",
                        created_at: "2026-03-12T12:00:00Z",
                        completed_at: null,
                        error_message: null,
                    },
                ],
            }),
        });
    });

    await page.goto("/tool/train");
    await page.getByRole("button", { name: "My Jobs" }).click();

    await expect(page.getByText("Humpback Flux")).toBeVisible();
});

test("background player page back button returns to the previous page", async ({ page }) => {
    await mockManifestRoute(page);

    await page.goto("/");
    await page.getByRole("link", { name: "Go to Background Player" }).click();
    await expect(page).toHaveURL("/background-player");
    await page.getByRole("button", { name: "Back" }).click();
    await expect(page).toHaveURL("/");
});
