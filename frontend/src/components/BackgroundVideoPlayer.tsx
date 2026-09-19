"use client";

// Seamless, continuously-looping background video player driven by a manifest of
// fixed-length "slots" (see SLOT_DURATION) rather than a single <video src>.
//
// Architecture:
// - Two <video> elements ("active" and "idle") are kept mounted at all times.
// While one plays, the other is silently loaded with the next clip in the
// background; when it's ready, we crossfade opacity between them (CROSSFADE_MS)
// and swap which ref is "active" — this hides buffering/seek latency that would
// otherwise cause a visible stall or flash on a single shared element.
// - Playback strategy: MSE (Media Source Extensions) vs. native <video src>.
// Where supported (see detectPlaybackStrategy), the player appends fragmented-MP4
// segments directly to a MediaSource buffer via lib/streaming/mse-loader, which
// allows precise, gapless slot boundaries and mid-clip prefetching. Browsers that
// don't reliably support this (notably iOS Safari) fall back to native <video>
// playback of whole clips, trading some seams for compatibility.
// - State machine: the player moves through uninitialized -> initializing ->
// running (see PlayerState), with a start/retry sequence (START_RETRY_DELAYS_MS)
// for transient failures, a prefetch step that stages the idle video ahead of the
// active clip's end, a crossfade transition when the idle clip is ready, and a
// visibility-recovery path that re-syncs playback if the tab was backgrounded
// long enough to drift from the expected slot (VISIBILITY_DRIFT_TOLERANCE_SECONDS).
// - Refs mirror state/callbacks (e.g. playbackStrategyRef, startFnRef,
// transitionFnRef): timers, event listeners, and worker message handlers are set
// up once and long-lived, so they close over refs — updated on every render —
// instead of state/functions captured at setup time, which would otherwise go
// stale and act on outdated values.

import { useCallback, useEffect, useRef, useState, type MutableRefObject } from "react";
import {
    createAbortError,
    isAbortError,
    isRetryablePlaybackError,
    isTimeoutAbortError,
    loadIntoVideo,
} from "@/lib/streaming/mse-loader";
import type {
    Manifest,
    QueueEntry,
    WorkerInMessage,
    WorkerOutMessage,
} from "@/lib/streaming/types";

const SLOT_DURATION = 30;
const LOAD_TIMEOUT_MS = 8000;
const CROSSFADE_MS = 1000;
const READY_STATE_METADATA = 1;
const READY_STATE_CURRENT_DATA = 2;
const START_RETRY_DELAYS_MS = [0, 300, 900];
const VISIBILITY_DRIFT_TOLERANCE_SECONDS = 1.5;
const KNOWN_MSE_CODECS = ["avc1.640028", "avc1.4d401f", "avc1.42E01E"].map(
    (codec) => `video/mp4; codecs="${codec}"`
);

export type PlaybackStatus = "loading" | "playing" | "error";

type PlayerState = "uninitialized" | "initializing" | "running";
type PlaybackStrategy = "mse" | "native";

interface BackgroundVideoPlayerProps {
    manifestUrl: string;
    overlayOpacity?: number;
    onPlaybackStateChange?: (status: PlaybackStatus) => void;
}

class RetryableStartError extends Error {
    constructor(message: string) {
        super(message);
        this.name = "RetryableStartError";
    }
}

const clipKey = (entry: QueueEntry) => `${entry.videoUrl}@${entry.clipStartSeconds}`;

function sleep(ms: number): Promise<void> {
    return new Promise((resolve) => {
        window.setTimeout(resolve, ms);
    });
}

function isIOSSafari(): boolean {
    if (typeof navigator === "undefined") {
        return false;
    }

    const ua = navigator.userAgent;
    const platform = navigator.platform;
    const touchPoints = navigator.maxTouchPoints ?? 0;
    const isiOSDevice = /iP(hone|ad|od)/i.test(ua) || (platform === "MacIntel" && touchPoints > 1);
    const isSafari =
        /Safari/i.test(ua) && !/Chrome|CriOS|EdgiOS|FxiOS|OPR|OPiOS|Firefox|Android/i.test(ua);

    return isiOSDevice && isSafari;
}

function detectPlaybackStrategy(): PlaybackStrategy {
    if (typeof window === "undefined") {
        return "native";
    }

    const mediaSource = window.MediaSource;
    if (typeof mediaSource === "undefined") {
        return "native";
    }

    if (isIOSSafari()) {
        return "native";
    }

    if (
        typeof mediaSource.isTypeSupported === "function" &&
        !KNOWN_MSE_CODECS.some((mimeType) => mediaSource.isTypeSupported(mimeType))
    ) {
        return "native";
    }

    return "mse";
}

function mediaHasCurrentData(video: HTMLVideoElement): boolean {
    return video.readyState >= READY_STATE_CURRENT_DATA && !video.ended && !video.error;
}

function nativeVideoErrorMessage(video: HTMLVideoElement): string {
    const error = video.error;
    if (!error) {
        return "Native video failed to load";
    }

    return error.message
        ? `Native video error (${error.code}: ${error.message})`
        : `Native video error (${error.code})`;
}

function abortReason(signal: AbortSignal): DOMException {
    const reason = signal.reason;
    if (reason instanceof DOMException && reason.name === "AbortError") {
        return reason;
    }
    if (reason instanceof Error) {
        return createAbortError(reason.message);
    }
    if (typeof reason === "string" && reason.length > 0) {
        return createAbortError(reason);
    }
    return createAbortError("Aborted");
}

function waitForReadyState(
    video: HTMLVideoElement,
    minReadyState: number,
    signal: AbortSignal
): Promise<void> {
    return new Promise((resolve, reject) => {
        if (signal.aborted) {
            reject(abortReason(signal));
            return;
        }

        if (video.readyState >= minReadyState) {
            resolve();
            return;
        }

        const onReady = () => {
            if (video.readyState >= minReadyState) {
                cleanup();
                resolve();
            }
        };

        const onError = () => {
            cleanup();
            reject(new RetryableStartError(nativeVideoErrorMessage(video)));
        };

        const onAbort = () => {
            cleanup();
            reject(abortReason(signal));
        };

        const cleanup = () => {
            video.removeEventListener("loadedmetadata", onReady);
            video.removeEventListener("loadeddata", onReady);
            video.removeEventListener("canplay", onReady);
            video.removeEventListener("canplaythrough", onReady);
            video.removeEventListener("seeked", onReady);
            video.removeEventListener("error", onError);
            signal.removeEventListener("abort", onAbort);
        };

        video.addEventListener("loadedmetadata", onReady);
        video.addEventListener("loadeddata", onReady);
        video.addEventListener("canplay", onReady);
        video.addEventListener("canplaythrough", onReady);
        video.addEventListener("seeked", onReady);
        video.addEventListener("error", onError);
        signal.addEventListener("abort", onAbort);
    });
}

async function loadIntoNativeVideo(
    video: HTMLVideoElement,
    entry: QueueEntry,
    signal: AbortSignal
): Promise<{ cleanup: () => void }> {
    const cleanup = () => {
        video.pause();
        video.removeAttribute("src");
        video.load();
    };

    try {
        video.src = entry.videoUrl;
        video.load();

        await waitForReadyState(video, READY_STATE_METADATA, signal);

        if (Math.abs(video.currentTime - entry.startSeconds) > 0.05) {
            video.currentTime = entry.startSeconds;
        }

        await waitForReadyState(video, READY_STATE_CURRENT_DATA, signal);
        return { cleanup };
    } catch (error) {
        cleanup();
        if (isAbortError(error) || error instanceof RetryableStartError) {
            throw error;
        }
        throw new RetryableStartError(error instanceof Error ? error.message : String(error));
    }
}

function isRetryableStartError(error: unknown): boolean {
    return (
        error instanceof RetryableStartError ||
        isRetryablePlaybackError(error) ||
        isTimeoutAbortError(error)
    );
}

export default function BackgroundVideoPlayer({
    manifestUrl,
    overlayOpacity = 0.4,
    onPlaybackStateChange,
}: BackgroundVideoPlayerProps) {
    const activeRef = useRef<HTMLVideoElement>(null);
    const idleRef = useRef<HTMLVideoElement>(null);
    const workerRef = useRef<Worker | null>(null);

    const [error, setError] = useState<string | null>(null);
    const [playbackStrategy, setPlaybackStrategy] = useState<PlaybackStrategy | null>(null);

    const playbackStrategyRef = useRef<PlaybackStrategy>("mse");
    const stateRef = useRef<PlayerState>("uninitialized");
    const startTokenRef = useRef(0);
    const preserveActiveOnNextStartRef = useRef(false);
    const idleReadyRef = useRef<string | null>(null);
    const activeClipRef = useRef<string | null>(null);
    const swappedRef = useRef(false);
    const transitioningRef = useRef(false);
    const pendingVisibilityRecoveryRef = useRef(false);
    const wasHiddenRef = useRef(false);

    const activeCleanupRef = useRef<(() => void) | null>(null);
    const idleCleanupRef = useRef<(() => void) | null>(null);

    const activeAbortRef = useRef<AbortController | null>(null);
    const prefetchAbortRef = useRef<AbortController | null>(null);

    const suppressErrorsRef = useRef(false);

    const onPlaybackStateChangeRef = useRef(onPlaybackStateChange);
    onPlaybackStateChangeRef.current = onPlaybackStateChange;
    const lastEmittedStatusRef = useRef<PlaybackStatus | null>(null);

    const emitStatus = useCallback((status: PlaybackStatus) => {
        if (status !== lastEmittedStatusRef.current) {
            lastEmittedStatusRef.current = status;
            onPlaybackStateChangeRef.current?.(status);
        }
    }, []);

    const getActive = useCallback(
        (): HTMLVideoElement | null => (swappedRef.current ? idleRef.current : activeRef.current),
        []
    );

    const getIdle = useCallback(
        (): HTMLVideoElement | null => (swappedRef.current ? activeRef.current : idleRef.current),
        []
    );

    const getActiveCleanup = useCallback(
        (): MutableRefObject<(() => void) | null> =>
            swappedRef.current ? idleCleanupRef : activeCleanupRef,
        []
    );

    const getIdleCleanup = useCallback(
        (): MutableRefObject<(() => void) | null> =>
            swappedRef.current ? activeCleanupRef : idleCleanupRef,
        []
    );

    const cleanupRef = useCallback((refObj: MutableRefObject<(() => void) | null>) => {
        if (!refObj.current) return;
        suppressErrorsRef.current = true;
        refObj.current();
        refObj.current = null;
        window.setTimeout(() => {
            suppressErrorsRef.current = false;
        }, 0);
    }, []);

    const cleanupFn = useCallback((fn: () => void) => {
        suppressErrorsRef.current = true;
        fn();
        window.setTimeout(() => {
            suppressErrorsRef.current = false;
        }, 0);
    }, []);

    const abortController = useCallback(
        (refObj: MutableRefObject<AbortController | null>, message: string) => {
            refObj.current?.abort(createAbortError(message));
            refObj.current = null;
        },
        []
    );

    const resetVideo = useCallback((video: HTMLVideoElement | null) => {
        if (!video) return;
        video.pause();
        video.style.opacity = "0";
    }, []);

    const abortPrefetchAndIdle = useCallback(() => {
        abortController(prefetchAbortRef, "Prefetch reset");
        cleanupRef(idleCleanupRef);
        idleReadyRef.current = null;
    }, [abortController, cleanupRef]);

    const abortAll = useCallback(() => {
        abortController(activeAbortRef, "Playback reset");
        abortController(prefetchAbortRef, "Prefetch reset");

        cleanupRef(activeCleanupRef);
        cleanupRef(idleCleanupRef);

        idleReadyRef.current = null;
        activeClipRef.current = null;
    }, [abortController, cleanupRef]);

    const loadEntry = useCallback(
        (video: HTMLVideoElement, entry: QueueEntry, signal: AbortSignal) => {
            if (playbackStrategyRef.current === "native") {
                return loadIntoNativeVideo(video, entry, signal);
            }

            return loadIntoVideo(
                video,
                entry.videoUrl,
                entry.indexUrl,
                entry.startSeconds,
                SLOT_DURATION,
                signal
            );
        },
        []
    );

    const requestRestart = useCallback(
        (preserveActive: boolean) => {
            const canPreserve =
                playbackStrategyRef.current === "mse" &&
                preserveActive &&
                stateRef.current === "running";

            startTokenRef.current += 1;
            transitioningRef.current = false;
            idleReadyRef.current = null;
            pendingVisibilityRecoveryRef.current = false;

            if (canPreserve) {
                preserveActiveOnNextStartRef.current = true;
                stateRef.current = "uninitialized";
                abortPrefetchAndIdle();
            } else {
                preserveActiveOnNextStartRef.current = false;
                stateRef.current = "uninitialized";
                abortAll();
                resetVideo(getActive());
                resetVideo(getIdle());
            }

            workerRef.current?.postMessage({
                type: "request",
            } satisfies WorkerInMessage);
        },
        [abortAll, abortPrefetchAndIdle, getActive, getIdle, resetVideo]
    );

    const prefetch = useCallback(
        async (queue: [QueueEntry, QueueEntry, QueueEntry]) => {
            if (playbackStrategyRef.current !== "mse") {
                return;
            }

            const idle = getIdle();
            if (!idle) return;

            const next = queue[1];
            const nextKey = clipKey(next);

            idleReadyRef.current = null;
            abortController(prefetchAbortRef, "Prefetch replaced");

            const controller = new AbortController();
            prefetchAbortRef.current = controller;

            const timeoutId = window.setTimeout(() => {
                controller.abort(createAbortError("Prefetch timed out"));
            }, LOAD_TIMEOUT_MS);

            try {
                const result = await loadIntoVideo(
                    idle,
                    next.videoUrl,
                    next.indexUrl,
                    next.startSeconds,
                    SLOT_DURATION,
                    controller.signal
                );

                if (prefetchAbortRef.current !== controller || controller.signal.aborted) {
                    cleanupFn(result.cleanup);
                    return;
                }

                getIdleCleanup().current = result.cleanup;
                idleReadyRef.current = nextKey;
            } catch (error) {
                if (isAbortError(error)) {
                    return;
                }
                console.error("[Player] prefetch failed:", error);
                if (stateRef.current === "running") {
                    requestRestart(true);
                }
            } finally {
                window.clearTimeout(timeoutId);
                if (prefetchAbortRef.current === controller) {
                    prefetchAbortRef.current = null;
                }
            }
        },
        [abortController, cleanupFn, getIdle, getIdleCleanup, requestRestart]
    );

    const start = useCallback(
        async (queue: [QueueEntry, QueueEntry, QueueEntry]) => {
            const token = ++startTokenRef.current;
            const preserveActive =
                playbackStrategyRef.current === "mse" && preserveActiveOnNextStartRef.current;

            preserveActiveOnNextStartRef.current = false;

            stateRef.current = "initializing";
            setError(null);
            transitioningRef.current = false;
            idleReadyRef.current = null;

            const target = preserveActive ? getIdle() : getActive();
            const currentVisible = preserveActive ? getActive() : null;
            const currentVisibleCleanupRef = preserveActive ? getActiveCleanup() : null;
            const targetCleanupRef = preserveActive ? getIdleCleanup() : getActiveCleanup();

            if (!target) {
                stateRef.current = "uninitialized";
                return;
            }

            if (!preserveActive) {
                abortAll();
                resetVideo(getActive());
                resetVideo(getIdle());
            } else {
                abortPrefetchAndIdle();
                resetVideo(target);
            }

            const current = queue[0];
            const currentKey = clipKey(current);

            for (let attempt = 0; attempt < START_RETRY_DELAYS_MS.length; attempt += 1) {
                if (token !== startTokenRef.current || stateRef.current !== "initializing") {
                    return;
                }

                const controller = new AbortController();
                activeAbortRef.current = controller;

                const timeoutId = window.setTimeout(() => {
                    controller.abort(createAbortError("Playback start timed out"));
                }, LOAD_TIMEOUT_MS);

                try {
                    const result = await loadEntry(target, current, controller.signal);

                    if (
                        token !== startTokenRef.current ||
                        controller.signal.aborted ||
                        stateRef.current !== "initializing"
                    ) {
                        cleanupFn(result.cleanup);
                        return;
                    }

                    targetCleanupRef.current = result.cleanup;
                    target.style.opacity = "1";

                    // play() can throw AbortError for browser-initiated reasons
                    // (power saving, tab backgrounding) — retry up to 3 times.
                    let playOk = false;
                    for (let pi = 0; pi < 3 && !playOk; pi++) {
                        try {
                            await target.play();
                            playOk = true;
                        } catch (playErr) {
                            // If our own AbortController fired, propagate immediately
                            if (controller.signal.aborted) throw playErr;
                            // Browser-initiated interruption — retry after delay
                            if (isAbortError(playErr) && pi < 2) {
                                await sleep(500 * (pi + 1));
                                if (token !== startTokenRef.current) throw playErr;
                                continue;
                            }
                            throw playErr;
                        }
                    }
                    if (!playOk) throw createAbortError("play() failed after retries");

                    if (
                        token !== startTokenRef.current ||
                        controller.signal.aborted ||
                        stateRef.current !== "initializing"
                    ) {
                        cleanupRef(targetCleanupRef);
                        return;
                    }

                    if (preserveActive && currentVisible && currentVisibleCleanupRef) {
                        const oldCleanupFn = currentVisibleCleanupRef.current;
                        currentVisibleCleanupRef.current = null;

                        currentVisible.style.opacity = "0";
                        swappedRef.current = !swappedRef.current;

                        window.setTimeout(() => {
                            currentVisible.pause();
                            if (oldCleanupFn) {
                                cleanupFn(oldCleanupFn);
                            }
                        }, CROSSFADE_MS);
                    }

                    activeClipRef.current = currentKey;
                    stateRef.current = "running";
                    emitStatus("playing");

                    if (playbackStrategyRef.current === "mse") {
                        prefetch(queue);
                    } else {
                        resetVideo(getIdle());
                    }

                    return;
                } catch (error) {
                    cleanupRef(targetCleanupRef);
                    resetVideo(target);

                    const nextDelay = START_RETRY_DELAYS_MS[attempt + 1];
                    if (
                        isRetryableStartError(error) &&
                        nextDelay !== undefined &&
                        token === startTokenRef.current &&
                        stateRef.current === "initializing"
                    ) {
                        await sleep(nextDelay);
                        continue;
                    }

                    if (isAbortError(error) && !isTimeoutAbortError(error)) {
                        return;
                    }

                    const message = error instanceof Error ? error.message : String(error);
                    console.error("[Player] start failed:", message);

                    if (token === startTokenRef.current) {
                        stateRef.current = "uninitialized";
                        setError(`Failed to load video: ${message}`);
                        emitStatus("error");
                    }
                    return;
                } finally {
                    window.clearTimeout(timeoutId);
                    if (activeAbortRef.current === controller) {
                        activeAbortRef.current = null;
                    }
                }
            }
        },
        [
            abortAll,
            abortPrefetchAndIdle,
            cleanupFn,
            cleanupRef,
            emitStatus,
            getActive,
            getActiveCleanup,
            getIdle,
            getIdleCleanup,
            loadEntry,
            prefetch,
            resetVideo,
        ]
    );

    const transition = useCallback(
        (queue: [QueueEntry, QueueEntry, QueueEntry]) => {
            if (playbackStrategyRef.current !== "mse") {
                return;
            }

            if (stateRef.current !== "running" || transitioningRef.current) {
                return;
            }

            const active = getActive();
            const idle = getIdle();
            if (!active || !idle) return;

            const expected = queue[0];
            const expectedKey = clipKey(expected);
            if (idleReadyRef.current !== expectedKey) {
                console.error(
                    "[Player] idle clip mismatch, restarting. expected:",
                    expectedKey,
                    "got:",
                    idleReadyRef.current
                );
                requestRestart(true);
                return;
            }

            transitioningRef.current = true;

            const oldActiveCleanupRef = getActiveCleanup();
            const oldCleanupFn = oldActiveCleanupRef.current;
            oldActiveCleanupRef.current = null;

            void idle.play().catch(() => {});
            idle.style.opacity = "1";
            active.style.opacity = "0";

            swappedRef.current = !swappedRef.current;
            idleReadyRef.current = null;
            activeClipRef.current = expectedKey;

            window.setTimeout(() => {
                active.pause();
                if (oldCleanupFn) {
                    cleanupFn(oldCleanupFn);
                }
                transitioningRef.current = false;
                if (stateRef.current === "running") {
                    prefetch(queue);
                }
            }, CROSSFADE_MS);
        },
        [cleanupFn, getActive, getActiveCleanup, getIdle, prefetch, requestRestart]
    );

    const startFnRef = useRef(start);
    startFnRef.current = start;

    const transitionFnRef = useRef(transition);
    transitionFnRef.current = transition;

    const requestRestartFnRef = useRef(requestRestart);
    requestRestartFnRef.current = requestRestart;

    const recoverPlayback = useCallback(
        async (queue: [QueueEntry, QueueEntry, QueueEntry]) => {
            const active = getActive();
            if (!active || stateRef.current !== "running") {
                await startFnRef.current(queue);
                return;
            }

            const expected = queue[0];
            const expectedKey = clipKey(expected);
            const aligned =
                Math.abs(active.currentTime - expected.startSeconds) <=
                VISIBILITY_DRIFT_TOLERANCE_SECONDS;

            if (activeClipRef.current === expectedKey && mediaHasCurrentData(active) && aligned) {
                try {
                    await active.play();
                    emitStatus("playing");
                    if (playbackStrategyRef.current === "mse") {
                        prefetch(queue);
                    }
                    return;
                } catch (error) {
                    console.error("[Player] visibility resume failed:", error);
                }
            }

            await startFnRef.current(queue);
        },
        [emitStatus, getActive, prefetch]
    );

    const recoverPlaybackFnRef = useRef(recoverPlayback);
    recoverPlaybackFnRef.current = recoverPlayback;

    useEffect(() => {
        const strategy = detectPlaybackStrategy();
        playbackStrategyRef.current = strategy;
        setPlaybackStrategy(strategy);
    }, []);

    useEffect(() => {
        if (!playbackStrategy) {
            return;
        }

        const controller = new AbortController();

        setError(null);
        stateRef.current = "uninitialized";
        emitStatus("loading");
        startTokenRef.current = 0;
        preserveActiveOnNextStartRef.current = false;
        idleReadyRef.current = null;
        activeClipRef.current = null;
        transitioningRef.current = false;
        swappedRef.current = false;
        pendingVisibilityRecoveryRef.current = false;
        wasHiddenRef.current = false;

        resetVideo(activeRef.current);
        resetVideo(idleRef.current);

        let worker: Worker | null = null;

        fetch(manifestUrl, { signal: controller.signal })
            .then((response) => {
                if (!response.ok) {
                    throw new Error(
                        `Manifest fetch failed: ${response.status} ${response.statusText}`
                    );
                }
                return response.json();
            })
            .then((manifest: Manifest) => {
                if (controller.signal.aborted) return;

                const eligible = manifest.videos.filter(
                    (video) => video.duration_seconds >= SLOT_DURATION
                );

                if (eligible.length === 0) {
                    setError(
                        `No eligible videos in manifest. ${manifest.videos.length} video(s) found, but none are >= ${SLOT_DURATION}s.`
                    );
                    emitStatus("error");
                    return;
                }

                worker = new Worker(new URL("../lib/streaming/timing-worker.ts", import.meta.url));
                workerRef.current = worker;

                worker.onmessage = (event: MessageEvent<WorkerOutMessage>) => {
                    const msg = event.data;
                    if (msg.type !== "queue") return;

                    if (pendingVisibilityRecoveryRef.current) {
                        pendingVisibilityRecoveryRef.current = false;
                        void recoverPlaybackFnRef.current(msg.queue);
                        return;
                    }

                    if (playbackStrategyRef.current === "native") {
                        if (
                            stateRef.current !== "running" ||
                            activeClipRef.current !== clipKey(msg.queue[0])
                        ) {
                            void startFnRef.current(msg.queue);
                        } else {
                            const active = getActive();
                            if (active) {
                                void active.play().catch(() => {});
                            }
                        }
                        return;
                    }

                    if (stateRef.current === "running") {
                        transitionFnRef.current(msg.queue);
                    } else {
                        void startFnRef.current(msg.queue);
                    }
                };

                worker.onerror = (workerError) => {
                    console.error("[TimingWorker] error:", workerError);
                    stateRef.current = "uninitialized";
                    setError(`Timing worker error: ${workerError.message}`);
                    emitStatus("error");
                };

                worker.postMessage({
                    type: "init",
                    videos: eligible,
                    baseUrl: manifest.base_url,
                } satisfies WorkerInMessage);
            })
            .catch((fetchError) => {
                if (fetchError.name === "AbortError") {
                    return;
                }

                const message =
                    fetchError instanceof Error ? fetchError.message : String(fetchError);
                console.error("[Player] manifest fetch failed:", message);
                stateRef.current = "uninitialized";
                setError(`Failed to load manifest: ${message}`);
                emitStatus("error");
            });

        return () => {
            controller.abort();
            stateRef.current = "uninitialized";
            startTokenRef.current += 1;
            preserveActiveOnNextStartRef.current = false;
            pendingVisibilityRecoveryRef.current = false;
            wasHiddenRef.current = false;
            abortAll();

            if (worker) {
                worker.terminate();
            }
            workerRef.current = null;
        };
    }, [abortAll, emitStatus, getActive, manifestUrl, playbackStrategy, resetVideo]);

    useEffect(() => {
        const onVisibilityChange = () => {
            if (document.visibilityState === "hidden") {
                wasHiddenRef.current = true;
                return;
            }

            if (!wasHiddenRef.current) {
                return;
            }

            wasHiddenRef.current = false;
            pendingVisibilityRecoveryRef.current = true;

            if (workerRef.current) {
                workerRef.current.postMessage({
                    type: "request",
                } satisfies WorkerInMessage);
                return;
            }

            requestRestartFnRef.current(false);
        };

        document.addEventListener("visibilitychange", onVisibilityChange);
        return () => {
            document.removeEventListener("visibilitychange", onVisibilityChange);
        };
    }, []);

    useEffect(() => {
        const active = activeRef.current;
        const idle = idleRef.current;

        const onError = (event: Event) => {
            if (suppressErrorsRef.current) return;

            const video = event.target as HTMLVideoElement;
            const mediaError = video.error;
            const detail = mediaError
                ? `code=${mediaError.code} message="${mediaError.message}"`
                : "unknown";

            console.error(`[Player] video error: ${detail}`);

            if (stateRef.current === "running") {
                if (playbackStrategyRef.current === "mse" && video !== getActive()) {
                    if (getIdleCleanup().current === null) {
                        return;
                    }
                    requestRestartFnRef.current(true);
                } else {
                    requestRestartFnRef.current(false);
                }
                return;
            }

            if (stateRef.current === "initializing") {
                requestRestartFnRef.current(false);
            }
        };

        active?.addEventListener("error", onError);
        idle?.addEventListener("error", onError);

        return () => {
            active?.removeEventListener("error", onError);
            idle?.removeEventListener("error", onError);
        };
    }, [getActive, getIdleCleanup]);

    if (error) {
        return (
            <div
                className="fixed inset-0 -z-10 flex items-center justify-center bg-black"
                aria-hidden="true"
            >
                <div className="max-w-lg p-6 text-center">
                    <p className="break-words font-mono text-sm text-red-400">{error}</p>
                </div>
            </div>
        );
    }

    return (
        <div
            className="fixed inset-0 -z-10 overflow-hidden"
            aria-hidden="true"
            data-playback-strategy={playbackStrategy ?? "pending"}
        >
            <video
                ref={activeRef}
                muted
                playsInline
                preload="auto"
                className="absolute top-1/2 left-1/2 min-h-full min-w-full -translate-x-1/2 -translate-y-1/2 object-cover transition-opacity duration-1000"
                style={{ opacity: 0 }}
            />
            <video
                ref={idleRef}
                muted
                playsInline
                preload="auto"
                className="absolute top-1/2 left-1/2 min-h-full min-w-full -translate-x-1/2 -translate-y-1/2 object-cover transition-opacity duration-1000"
                style={{ opacity: 0 }}
            />
            <div
                className="absolute inset-0"
                style={{
                    backgroundColor: `rgba(0, 0, 0, ${overlayOpacity})`,
                }}
            />
        </div>
    );
}
