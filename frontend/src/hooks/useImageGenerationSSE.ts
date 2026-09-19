"use client";

// Drives one image generation at a time over the shared /sse/events stream.
//
// submitGeneration POSTs /images/generate (apiService.generateImage, so a 401
// logs the user out like any other API call) and stores the returned
// generation_id in a ref so the long-lived SSE callback, registered once on
// mount, can filter events for the active generation without going stale.
// If the stream is not known to be open when a generation starts, or it drops
// mid-generation, the hook polls /images/generation/{id}/status every
// POLL_INTERVAL_MS instead, so a result is never lost to a flaky connection.
// The polling helpers are memoised and only touch refs and setState, which is
// what lets the SSE effect list them as dependencies without reconnecting.

import { useState, useEffect, useRef, useCallback } from "react";
import { createAuthenticatedSSE } from "@/lib/sse";
import { getAuthToken, withAuthHeaders } from "@/lib/auth";
import { apiFetch, apiService, formatApiError } from "@/lib/api";

interface GenerationState {
    generationId: string | null;
    status: "idle" | "started" | "completed" | "failed";
    imageUrl: string | null;
    imageId: string | null;
    error: string | null;
}

const POLL_INTERVAL_MS = 3_000;

const IDLE_STATE: GenerationState = {
    generationId: null,
    status: "idle",
    imageUrl: null,
    imageId: null,
    error: null,
};

/**
 * Submits image generations and exposes their live status.
 *
 * Returns `submitGeneration` to kick off a generation, `reset` to return to
 * idle, and reactive state that updates as SSE events (or polling results)
 * arrive. `sseConnected` reports whether the event stream is currently open.
 */
export function useImageGenerationSSE() {
    const [state, setState] = useState<GenerationState>(IDLE_STATE);
    const [sseConnected, setSseConnected] = useState(false);

    const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);
    const activeGenIdRef = useRef<string | null>(null);

    const stopPolling = useCallback(() => {
        if (pollRef.current) {
            clearInterval(pollRef.current);
            pollRef.current = null;
        }
    }, []);

    const pollStatus = useCallback(
        async (genId: string) => {
            try {
                const res = await apiFetch(`/images/generation/${genId}/status`, {
                    headers: withAuthHeaders(),
                    timeoutMs: 10_000,
                });
                if (!res.ok) return;
                const data = await res.json();

                if (data.status === "completed") {
                    setState({
                        generationId: genId,
                        status: "completed",
                        imageUrl: data.image_url,
                        imageId: data.image_id ?? null,
                        error: null,
                    });
                    stopPolling();
                } else if (data.status === "failed") {
                    setState({
                        generationId: genId,
                        status: "failed",
                        imageUrl: null,
                        imageId: null,
                        error: data.error || "Generation failed",
                    });
                    stopPolling();
                }
            } catch {
                // Network error during a poll; the next interval retries.
            }
        },
        [stopPolling]
    );

    const startPolling = useCallback(
        (genId: string) => {
            if (pollRef.current) return;
            pollRef.current = setInterval(() => void pollStatus(genId), POLL_INTERVAL_MS);
        },
        [pollStatus]
    );

    useEffect(() => {
        const token = getAuthToken();
        if (!token) return;

        const connection = createAuthenticatedSSE(
            "/sse/events",
            token,
            (event) => {
                const genId = activeGenIdRef.current;
                if (!genId) return;

                if (
                    event.event !== "image_generation_started" &&
                    event.event !== "image_generation_completed" &&
                    event.event !== "image_generation_failed"
                ) {
                    return;
                }

                try {
                    const data = JSON.parse(event.data);
                    if (data.generation_id !== genId) return;

                    if (event.event === "image_generation_completed") {
                        setState({
                            generationId: genId,
                            status: "completed",
                            imageUrl: data.image_url,
                            imageId: data.image_id ?? null,
                            error: null,
                        });
                        stopPolling();
                    } else if (event.event === "image_generation_failed") {
                        setState({
                            generationId: genId,
                            status: "failed",
                            imageUrl: null,
                            imageId: null,
                            error: data.error || "Generation failed",
                        });
                        stopPolling();
                    }
                    // image_generation_started is already reflected optimistically by submitGeneration.
                } catch {
                    // Malformed JSON — ignore.
                }
            },
            (err) => {
                console.warn("[sse] Image generation connection error:", err.message);
                setSseConnected(false);
                if (activeGenIdRef.current) {
                    startPolling(activeGenIdRef.current);
                }
            },
            () => setSseConnected(true)
        );

        return () => {
            connection.close();
            stopPolling();
        };
    }, [startPolling, stopPolling]);

    const submitGeneration = useCallback(
        async (options: {
            prompt: string;
            species_name?: string | null;
            is_freeform?: boolean;
            lora_model_id?: string | null;
        }) => {
            setState({ ...IDLE_STATE, status: "started" });

            try {
                const { generation_id: genId } = await apiService.generateImage({
                    prompt: options.prompt,
                    species_name: options.species_name ?? null,
                    is_freeform: options.is_freeform ?? true,
                    lora_model_id: options.lora_model_id ?? null,
                });

                activeGenIdRef.current = genId;
                setState((prev) => ({ ...prev, generationId: genId }));

                if (!sseConnected) {
                    startPolling(genId);
                }
            } catch (err) {
                setState({ ...IDLE_STATE, status: "failed", error: formatApiError(err) });
            }
        },
        [sseConnected, startPolling]
    );

    const reset = useCallback(() => {
        activeGenIdRef.current = null;
        stopPolling();
        setState(IDLE_STATE);
    }, [stopPolling]);

    return {
        submitGeneration,
        reset,
        isGenerating: state.status === "started",
        generationStatus: state.status,
        imageUrl: state.imageUrl,
        imageId: state.imageId,
        error: state.error,
        generationId: state.generationId,
        sseConnected,
    };
}
