import { expect, test } from "@playwright/test";
import { localSession, mockSession } from "./helpers";

test.describe("User flows", () => {
    test("register then login and reach the home page as an authenticated user", async ({
        page,
    }) => {
        // 1. Register
        await page.route("**/api/v1/users/register", async (route) => {
            await route.fulfill({
                status: 201,
                contentType: "application/json",
                body: JSON.stringify({
                    id: localSession.user_id,
                    email: "new@ecoloop.ai",
                    display_name: "New User",
                    role: "user",
                    email_status: "pending",
                    admin_approval: "pending",
                    created_at: "2026-03-12T12:00:00Z",
                }),
            });
        });

        await page.goto("/register");
        await page.getByLabel("Display name").fill("New User");
        await page.getByLabel("Email address").fill("new@ecoloop.ai");
        await page.getByLabel(/^Password$/).fill("test-password-123");
        await page.getByLabel("Confirm password").fill("test-password-123");
        await page.getByRole("button", { name: "Create account" }).click();

        await expect(
            page.getByText("Account created! Check your email for a verification link.")
        ).toBeVisible();

        // 2. Navigate to login (the link carries no redirect parameter)
        await page.getByRole("link", { name: "Sign in" }).click();
        await expect(page).toHaveURL(/\/login/);

        // 3. Login
        await page.route("**/api/v1/auth/login", async (route) => {
            await route.fulfill({
                status: 200,
                contentType: "application/json",
                body: JSON.stringify({
                    access_token: "new-token",
                    token_type: "bearer",
                    ...localSession,
                    email: "new@ecoloop.ai",
                }),
            });
        });
        await page.route("**/api/v1/auth/me", async (route) => {
            await route.fulfill({
                status: 200,
                contentType: "application/json",
                body: JSON.stringify({ ...localSession, email: "new@ecoloop.ai" }),
            });
        });

        await page.getByLabel("Email address").fill("new@ecoloop.ai");
        await page.getByLabel("Password").fill("test-password-123");
        await page.getByRole("button", { name: "Sign in" }).click();

        // Without a redirect parameter the login lands on the home page, authenticated
        await expect(page).toHaveURL("/", { timeout: 10_000 });
        await expect(page.getByRole("link", { name: "Go to Profile" })).toBeVisible();
    });

    test("contact form submits successfully", async ({ page }) => {
        await page.route("**/api/v1/contact", async (route) => {
            await route.fulfill({
                status: 200,
                contentType: "application/json",
                body: JSON.stringify({ message: "ok" }),
            });
        });

        await page.goto("/contact");

        await page.getByLabel("Your Name").fill("Marine Researcher");
        await page.getByLabel("Email Address").fill("marine@ocean.org");
        await page.getByLabel("Subject").fill("Whale sighting data");
        await page
            .getByLabel("Your Message")
            .fill("I have a dataset of whale sightings to contribute.");

        await page.getByRole("button", { name: "Send Message" }).click();

        await expect(
            page.getByText("Thanks for reaching out! We'll respond shortly.")
        ).toBeVisible();
    });

    test("contact form blocks submission when required fields are empty", async ({ page }) => {
        let contactRequests = 0;
        await page.route("**/api/v1/contact", async (route) => {
            contactRequests += 1;
            await route.fulfill({
                status: 200,
                contentType: "application/json",
                body: JSON.stringify({ message: "ok" }),
            });
        });

        await page.goto("/contact");

        await page.getByRole("button", { name: "Send Message" }).click();

        // Every field is `required`, so the browser's constraint validation stops the
        // submit before any request is made and flags the first empty field.
        const nameInput = page.getByLabel("Your Name");
        await expect(nameInput).toHaveAttribute("required", "");
        expect(await nameInput.evaluate((el: HTMLInputElement) => el.validity.valueMissing)).toBe(
            true
        );
        await expect(nameInput).toBeFocused();
        expect(contactRequests).toBe(0);
        await expect(page.getByText("Thanks for reaching out!")).toHaveCount(0);
    });

    test("protected route redirects unauthenticated users to login", async ({ page }) => {
        await page.goto("/tool/landing");
        await expect(page).toHaveURL(/\/login\?redirect=%2Ftool%2Flanding/);
    });

    test("protected route redirects with current path encoded", async ({ page }) => {
        await page.goto("/tool/train");
        await expect(page).toHaveURL(/\/login\?redirect=%2Ftool%2Ftrain/);
    });

    test("session persistence - authenticated user can access protected routes directly", async ({
        page,
    }) => {
        await mockSession(page);
        await page.goto("/tool/landing");

        await expect(page.getByText("Dive In.")).toBeVisible();
        await expect(page).toHaveURL("/tool/landing");
    });

    test("invalid login shows error message", async ({ page }) => {
        await page.route("**/api/v1/auth/login", async (route) => {
            await route.fulfill({
                status: 401,
                contentType: "application/json",
                body: JSON.stringify({ detail: "Invalid credentials" }),
            });
        });

        await page.goto("/login");
        await page.getByLabel("Email address").fill("wrong@example.com");
        await page.getByLabel("Password").fill("bad-password");
        await page.getByRole("button", { name: "Sign in" }).click();

        await expect(page.getByText(/Invalid credentials|Login failed/)).toBeVisible();
    });

    test("register form blocks passwords shorter than 8 characters", async ({ page }) => {
        let registerRequests = 0;
        await page.route("**/api/v1/users/register", async (route) => {
            registerRequests += 1;
            await route.fulfill({ status: 201, contentType: "application/json", body: "{}" });
        });

        await page.goto("/register");
        await page.getByLabel("Display name").fill("Test User");
        await page.getByLabel("Email address").fill("test@ecoloop.ai");
        await page.getByLabel(/^Password$/).fill("short");
        await page.getByLabel("Confirm password").fill("short");
        await page.getByRole("button", { name: "Create account" }).click();

        // The password inputs declare minLength=8, so the browser's constraint
        // validation rejects the submit before the form handler (and its
        // "Password must be at least 8 characters." message) runs.
        const passwordInput = page.getByLabel(/^Password$/);
        await expect(passwordInput).toHaveAttribute("minlength", "8");
        expect(await passwordInput.evaluate((el: HTMLInputElement) => el.validity.tooShort)).toBe(
            true
        );
        await expect(passwordInput).toBeFocused();
        expect(registerRequests).toBe(0);
    });

    test("register form validates password match", async ({ page }) => {
        await page.goto("/register");
        await page.getByLabel("Display name").fill("Test User");
        await page.getByLabel("Email address").fill("test@ecoloop.ai");
        await page.getByLabel(/^Password$/).fill("super-secret-1");
        await page.getByLabel("Confirm password").fill("super-secret-2");
        await page.getByRole("button", { name: "Create account" }).click();

        await expect(page.getByText("Passwords do not match")).toBeVisible();
    });

    test("home page get-started button navigates unauthenticated user to login", async ({
        page,
    }) => {
        await page.route("**/api/v1/auth/me", async (route) => {
            await route.fulfill({ status: 401, contentType: "application/json", body: "{}" });
        });

        await page.goto("/");

        const cta = page.getByRole("button", { name: "Click here to get started!" });
        await expect(cta).toBeEnabled(); // disabled until the session check completes
        await cta.click();

        await expect(page).toHaveURL(/\/login\?redirect=%2Ftool%2Flanding/, { timeout: 10_000 });
    });

    test("login page has link to register page", async ({ page }) => {
        await page.goto("/login");

        const registerLink = page.getByRole("link", { name: "Register", exact: true });
        await expect(registerLink).toBeVisible();
        await registerLink.click();

        await expect(page).toHaveURL("/register");
    });

    test("register page has link back to login", async ({ page }) => {
        await page.goto("/register");

        const signInLink = page.getByRole("link", { name: "Sign in" });
        await expect(signInLink).toBeVisible();
        await signInLink.click();

        await expect(page).toHaveURL(/\/login/);
    });

    test("error recovery - user retries after failed login", async ({ page }) => {
        let attemptCount = 0;

        await page.route("**/api/v1/auth/login", async (route) => {
            attemptCount += 1;
            if (attemptCount === 1) {
                await route.fulfill({
                    status: 500,
                    contentType: "application/json",
                    body: JSON.stringify({ detail: "Server error" }),
                });
            } else {
                await route.fulfill({
                    status: 200,
                    contentType: "application/json",
                    body: JSON.stringify({
                        access_token: "recovered-token",
                        token_type: "bearer",
                        ...localSession,
                    }),
                });
            }
        });
        await page.route("**/api/v1/auth/me", async (route) => {
            await route.fulfill({
                status: 200,
                contentType: "application/json",
                body: JSON.stringify(localSession),
            });
        });

        await page.goto("/login?redirect=%2Ftool%2Flanding");

        // First attempt fails
        await page.getByLabel("Email address").fill(localSession.email);
        await page.getByLabel("Password").fill("password");
        await page.getByRole("button", { name: "Sign in" }).click();
        await expect(page.getByText(/Server error|Login failed/)).toBeVisible();

        // Second attempt succeeds
        await page.getByLabel("Password").fill("password");
        await page.getByRole("button", { name: "Sign in" }).click();

        await expect(page).toHaveURL("/tool/landing", { timeout: 10_000 });
    });
});
