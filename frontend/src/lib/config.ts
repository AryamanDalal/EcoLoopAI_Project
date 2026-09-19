// Resolves the backend API base URL (including the "/api/v1" prefix) once per
// page load, same-origin first.
//
// When NEXT_PUBLIC_API_URL is set at build time it is used verbatim. Otherwise
// the browser probes same-origin "/api/v1", which next.config.ts rewrites to
// the backend, and only then, when the page is not served from localhost and
// NEXT_PUBLIC_FALLBACK_API_URL is set, a second separately hosted origin.
// No production URL is hardcoded: a fork that forgets to configure either
// variable must never silently send its users' credentials to someone else's
// backend. The winning candidate is memoised for the lifetime of the page.

const LOCAL_API_URL = "/api/v1";
const API_PROBE_TIMEOUT_MS = 4_000;

const explicitApiUrl = normalizeApiUrl(process.env.NEXT_PUBLIC_API_URL);
const fallbackApiUrl = normalizeApiUrl(process.env.NEXT_PUBLIC_FALLBACK_API_URL);

let resolvedApiUrlPromise: Promise<string> | null = null;

function normalizeApiUrl(value: string | null | undefined): string | null {
    if (!value) {
        return null;
    }

    return value.replace(/\/+$/, "");
}

function isLocalHostname(hostname: string): boolean {
    return hostname === "localhost" || hostname === "127.0.0.1" || hostname === "0.0.0.0";
}

function getApiCandidates(): string[] {
    if (explicitApiUrl) {
        return [explicitApiUrl];
    }

    if (typeof window === "undefined") {
        return [LOCAL_API_URL];
    }

    const candidates = [LOCAL_API_URL];

    // A local dev server has the rewrite proxy, so a remote fallback would only
    // mask a misconfigured backend.
    if (fallbackApiUrl && !isLocalHostname(window.location.hostname)) {
        candidates.push(fallbackApiUrl);
    }

    return [...new Set(candidates)];
}

// Probes a candidate base URL with an unauthenticated GET /auth/me. A 401 is
// fine: we only need to know that a real backend answered. The backend stamps
// every response with X-Request-ID and answers in JSON, whereas an unproxied
// Next.js route returns an HTML 404, so those two signals separate the cases.
async function probeApiCandidate(candidate: string): Promise<boolean> {
    const controller = new AbortController();
    const timeoutId = window.setTimeout(() => controller.abort(), API_PROBE_TIMEOUT_MS);

    try {
        const response = await fetch(`${candidate}/auth/me`, {
            method: "GET",
            headers: { Accept: "application/json" },
            cache: "no-store",
            signal: controller.signal,
        });

        const contentType = response.headers.get("content-type") ?? "";
        return response.headers.has("x-request-id") || contentType.includes("application/json");
    } catch (error) {
        const message = error instanceof Error ? error.message : String(error);
        console.warn("[config] API probe failed", { candidate, message });
        return false;
    } finally {
        window.clearTimeout(timeoutId);
    }
}

/**
 * Returns the API base URL every client module should prefix its paths with.
 *
 * Resolves once per page load and caches the promise, so concurrent callers
 * share a single probe. When no candidate answers, the first candidate is
 * still returned so callers get a usable URL and surface a normal request
 * error instead of hanging.
 */
export async function resolveApiUrl(): Promise<string> {
    if (resolvedApiUrlPromise) {
        return resolvedApiUrlPromise;
    }

    resolvedApiUrlPromise = (async () => {
        const candidates = getApiCandidates();

        if (candidates.length === 1 || typeof window === "undefined") {
            return candidates[0];
        }

        for (const candidate of candidates) {
            if (await probeApiCandidate(candidate)) {
                if (candidate !== candidates[0]) {
                    console.warn("[config] Falling back to alternate API origin", {
                        selected: candidate,
                        attempted: candidates,
                    });
                }
                return candidate;
            }
        }

        console.warn("[config] No API probe succeeded; defaulting to first candidate", {
            candidates,
        });
        return candidates[0];
    })();

    return resolvedApiUrlPromise;
}
