// Authenticated Server-Sent Events client built on fetch + ReadableStream.
//
// Native EventSource cannot send an Authorization header, and the backend
// guards /sse/events with the same bearer token as the REST API, so the
// text/event-stream protocol is parsed by hand here. The connection reconnects
// with jittered exponential backoff on network or server errors and when the
// server closes an open stream, but never on 401: an expired token would only
// fail again, so the caller is told once and left to re-authenticate.

import { resolveApiUrl } from "@/lib/config";

export interface SSEEvent {
    event: string;
    data: string;
}

export interface SSEConnection {
    close: () => void;
}

/**
 * Opens an authenticated SSE stream at `path` (relative to the API base URL).
 *
 * `onEvent` receives each dispatched event; `onError` is called for every
 * failed attempt and whenever an open stream ends (the stream then reconnects
 * unless the failure was a 401), so callers can fall back to polling;
 * `onOpen` fires each time a stream is established, including after a
 * reconnect, so callers can flip their "live" indicators and stop any polling
 * fallback. The returned handle closes the stream and cancels reconnects.
 */
export function createAuthenticatedSSE(
    path: string,
    token: string,
    onEvent: (event: SSEEvent) => void,
    onError: (error: Error) => void,
    onOpen?: () => void
): SSEConnection {
    let closed = false;
    let abortController = new AbortController();
    let delay = 1000;
    const MAX_DELAY = 30_000;

    async function connect() {
        if (closed) return;
        abortController = new AbortController();

        try {
            const baseUrl = await resolveApiUrl();
            const url = `${baseUrl}${path}`;
            const response = await fetch(url, {
                headers: {
                    Authorization: `Bearer ${token}`,
                    Accept: "text/event-stream",
                },
                signal: abortController.signal,
            });

            if (!response.ok) {
                if (response.status === 401) {
                    console.warn("[sse] 401 — authentication expired, will not reconnect");
                    onError(new Error("Authentication expired"));
                    return;
                }
                console.error("[sse] Connection failed", {
                    status: response.status,
                    url,
                    requestId: response.headers.get("x-request-id"),
                });
                throw new Error(`SSE connection failed: ${response.status}`);
            }

            if (!response.body) {
                throw new Error("SSE response has no body");
            }

            const reader = response.body.getReader();
            const decoder = new TextDecoder();
            delay = 1000; // A successful connection resets the backoff.
            onOpen?.();

            let buffer = "";
            let currentEvent = "";
            let currentData = "";

            function processLine(line: string): void {
                if (line === "") {
                    // A blank line dispatches the buffered event.
                    if (currentData) {
                        onEvent({ event: currentEvent || "message", data: currentData });
                    }
                    currentEvent = "";
                    currentData = "";
                } else if (line.startsWith(":")) {
                    // Comment line — the backend uses these as heartbeats.
                } else if (line.startsWith("event:")) {
                    currentEvent = line.slice(6).trimStart();
                } else if (line.startsWith("data:")) {
                    // Multiple data: lines are concatenated with "\n" per the SSE spec.
                    const payload = line.slice(5).trimStart();
                    currentData = currentData ? `${currentData}\n${payload}` : payload;
                }
                // Unknown fields are ignored per the SSE spec.
            }

            while (true) {
                const { done, value } = await reader.read();
                if (done) break;

                buffer += decoder.decode(value, { stream: true });
                const lines = buffer.split("\n");
                buffer = lines.pop()!; // Keep the incomplete last line for the next chunk.

                for (const rawLine of lines) {
                    // Tolerate CRLF line endings so a trailing "\r" never reaches JSON.parse.
                    processLine(rawLine.endsWith("\r") ? rawLine.slice(0, -1) : rawLine);
                }
            }

            // A clean EOF (idle-timeout proxies and server restarts do this) is still
            // a dropped stream: the caller flips to disconnected and resumes polling
            // until onOpen fires on the reconnect.
            if (!closed) onError(new Error("SSE stream ended"));
        } catch (err) {
            if (closed) return;
            if (err instanceof DOMException && err.name === "AbortError") return;
            onError(err instanceof Error ? err : new Error(String(err)));
        }

        if (!closed) {
            const jitter = Math.random() * 1000;
            const totalDelay = delay + jitter;
            console.info(`[sse] Reconnecting in ${Math.round(totalDelay)}ms (backoff=${delay}ms)`);
            await new Promise((r) => setTimeout(r, totalDelay));
            delay = Math.min(delay * 2, MAX_DELAY);
            connect();
        }
    }

    connect();

    return {
        close() {
            closed = true;
            abortController.abort();
        },
    };
}
