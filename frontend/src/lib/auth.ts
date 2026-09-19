// Client-side bearer-token storage and the helpers that attach it to requests.
//
// The backend issues a JWT on login. The browser keeps it in localStorage under
// AUTH_TOKEN_KEY and sends it as an Authorization header on every REST call
// (withAuthHeaders) and on the SSE stream (lib/sse.ts). A header rather than a
// cookie because the frontend and API may be served from different origins
// (see lib/config.ts). Every write dispatches AUTH_TOKEN_CHANGED_EVENT on window
// so AuthSessionProvider can re-check the session in the same tab; the
// built-in "storage" event only fires in other tabs.

export const AUTH_TOKEN_KEY = "ecoloop_auth_token";
export const AUTH_TOKEN_CHANGED_EVENT = "auth-token-changed";

export function getAuthToken(): string | null {
    if (typeof window === "undefined") {
        return null;
    }
    return window.localStorage.getItem(AUTH_TOKEN_KEY);
}

export function setAuthToken(token: string): void {
    if (typeof window === "undefined") {
        return;
    }
    window.localStorage.setItem(AUTH_TOKEN_KEY, token);
    window.dispatchEvent(new Event(AUTH_TOKEN_CHANGED_EVENT));
}

export function clearAuthToken(): void {
    if (typeof window === "undefined") {
        return;
    }
    window.localStorage.removeItem(AUTH_TOKEN_KEY);
    window.dispatchEvent(new Event(AUTH_TOKEN_CHANGED_EVENT));
}

/** Copies `init` into a Headers object and adds the bearer token when one is stored. */
export function withAuthHeaders(init?: HeadersInit): HeadersInit {
    const headers = new Headers(init ?? {});
    const token = getAuthToken();
    if (token) {
        headers.set("Authorization", `Bearer ${token}`);
    }
    return headers;
}

/**
 * Returns a post-login redirect target that is safe to hand to
 * window.location.replace, or "/" when the requested one is not.
 *
 * Only same-origin absolute paths are accepted. Protocol-relative forms are
 * rejected up front ("//evil.com", and "/\evil.com" because the URL parser
 * treats a backslash as a slash in http(s) URLs), and the path is then resolved
 * against the current origin as a second line of defence, so a crafted
 * ?redirect= link cannot send a freshly logged-in user off-site.
 */
export function getSafeRedirectPath(redirectPath: string | null | undefined): string {
    if (!redirectPath || !redirectPath.startsWith("/") || /^\/[/\\]/.test(redirectPath)) {
        return "/";
    }

    if (typeof window !== "undefined") {
        try {
            const resolved = new URL(redirectPath, window.location.origin);
            if (resolved.origin !== window.location.origin) {
                return "/";
            }
            return `${resolved.pathname}${resolved.search}${resolved.hash}`;
        } catch {
            return "/";
        }
    }

    return redirectPath;
}
