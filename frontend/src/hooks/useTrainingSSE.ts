"use client";

// Keeps a training-job list live over the shared /sse/events stream.
//
// training_update events patch the matching job in place. An event for a job
// the list has never seen (started in another tab, or before this page
// mounted) triggers a full fetchJobs() refresh instead. The current jobs are
// mirrored into a ref so that check runs outside the setJobs updater: React
// may invoke updaters more than once, so they must stay free of side effects.
// Without a token, or whenever the stream errors, the hook polls fetchJobs
// every FALLBACK_POLL_INTERVAL ms until the stream is open again.

import { useState, useEffect, useRef, useCallback } from "react";
import type { Dispatch, SetStateAction } from "react";
import { createAuthenticatedSSE } from "@/lib/sse";
import { getAuthToken } from "@/lib/auth";
import type { TrainingJob } from "@/types/lora";

/** Payload of a training_update event (built by backend build_training_update_event). */
interface TrainingUpdateEvent {
    type: string;
    job_id: string;
    status: string;
    model_name: string;
    progress?: number | null;
    error_message?: string | null;
    completed_at?: string | null;
    output_model_id?: string | null;
    timestamp: string;
}

const FALLBACK_POLL_INTERVAL = 60_000;

/**
 * Subscribes `jobs` to real-time training updates.
 *
 * `connected` is true while the event stream is open, so the page can show a
 * live indicator and know that `jobs` reflects the server without polling.
 */
export function useTrainingSSE(
    jobs: TrainingJob[],
    setJobs: Dispatch<SetStateAction<TrainingJob[]>>,
    fetchJobs: () => Promise<void>
): { connected: boolean } {
    const [connected, setConnected] = useState(false);
    const pollIntervalRef = useRef<ReturnType<typeof setInterval> | null>(null);

    const jobsRef = useRef(jobs);
    useEffect(() => {
        jobsRef.current = jobs;
    }, [jobs]);

    const startPolling = useCallback(() => {
        if (pollIntervalRef.current) return;
        pollIntervalRef.current = setInterval(() => void fetchJobs(), FALLBACK_POLL_INTERVAL);
    }, [fetchJobs]);

    const stopPolling = useCallback(() => {
        if (pollIntervalRef.current) {
            clearInterval(pollIntervalRef.current);
            pollIntervalRef.current = null;
        }
    }, []);

    useEffect(() => {
        const token = getAuthToken();
        if (!token) {
            startPolling();
            return stopPolling;
        }

        const connection = createAuthenticatedSSE(
            "/sse/events",
            token,
            (event) => {
                if (event.event !== "training_update") return;

                let update: TrainingUpdateEvent;
                try {
                    update = JSON.parse(event.data);
                } catch {
                    return; // Malformed JSON — ignore.
                }

                if (!jobsRef.current.some((job) => job.id === update.job_id)) {
                    void fetchJobs();
                    return;
                }

                setJobs((prev) =>
                    prev.map((job) => {
                        if (job.id !== update.job_id) return job;
                        return {
                            ...job,
                            status: update.status as TrainingJob["status"],
                            progress: update.progress ?? job.progress,
                            error_message: update.error_message ?? job.error_message,
                            completed_at: update.completed_at ?? job.completed_at,
                            output_model_id: update.output_model_id ?? job.output_model_id,
                        };
                    })
                );
            },
            (error) => {
                console.warn("[sse] Connection error:", error.message);
                setConnected(false);
                startPolling();
            },
            () => {
                setConnected(true);
                stopPolling();
            }
        );

        return () => {
            connection.close();
            stopPolling();
        };
    }, [setJobs, fetchJobs, startPolling, stopPolling]);

    return { connected };
}
