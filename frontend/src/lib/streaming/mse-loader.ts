// MSE loader: fetches bounded byte ranges from fragmented MP4 files and feeds
// them into a <video> element through Media Source Extensions.
//
// Loading is progressive: the init segment and the first fragment are appended
// before loadIntoVideo resolves so playback can start, and the remaining
// fragments of the clip stream in the background. Every fetch carries a
// bounded Range header (the per-video index maps timestamps to byte offsets)
// and honours the caller's AbortSignal so a slot change cancels instantly.
// Failures are classified for BackgroundVideoPlayer's retry loop:
// RetryablePlaybackError for transient network/5xx problems, PlaybackError for
// definitive ones such as a 404, and AbortError DOMExceptions pass through.

import type { VideoIndex } from "./types";

const indexCache = new Map<string, VideoIndex>();
const initCache = new Map<string, ArrayBuffer>();

type RetryablePlaybackStage = "index" | "init" | "fragment";

/** A definitive failure (e.g. HTTP 404): retrying the same request cannot help. */
export class PlaybackError extends Error {
    constructor(message: string) {
        super(message);
        this.name = "PlaybackError";
    }
}

/** A transient failure (network error, 5xx, 429...) worth retrying after a delay. */
export class RetryablePlaybackError extends Error {
    readonly stage: RetryablePlaybackStage;

    constructor(stage: RetryablePlaybackStage, message: string) {
        super(message);
        this.name = "RetryablePlaybackError";
        this.stage = stage;
    }
}

export function createAbortError(message: string): DOMException {
    return new DOMException(message, "AbortError");
}

export function isAbortError(error: unknown): error is DOMException {
    return error instanceof DOMException && error.name === "AbortError";
}

export function isRetryablePlaybackError(error: unknown): error is RetryablePlaybackError {
    return error instanceof RetryablePlaybackError;
}

export function isTimeoutAbortError(error: unknown): boolean {
    return isAbortError(error) && /timed out/i.test(error.message);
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

function retryableStatus(status: number): boolean {
    return status === 408 || status === 425 || status === 429 || status >= 500;
}

// Wraps an unknown fetch failure as retryable while letting already-classified
// errors (aborts, retryable, definitive) through unchanged.
function asRetryablePlaybackError(
    stage: RetryablePlaybackStage,
    label: string,
    error: unknown
): RetryablePlaybackError | PlaybackError | DOMException {
    if (isAbortError(error)) {
        return error;
    }

    if (isRetryablePlaybackError(error) || error instanceof PlaybackError) {
        return error;
    }

    const message = error instanceof Error ? error.message : String(error);
    return new RetryablePlaybackError(stage, `${label}: ${message}`);
}

function ensureFetchOk(response: Response, stage: RetryablePlaybackStage, label: string): void {
    if (response.ok) {
        return;
    }

    const message = `${label} failed: ${response.status}`;
    if (retryableStatus(response.status)) {
        throw new RetryablePlaybackError(stage, message);
    }
    throw new PlaybackError(message);
}

function findFragmentIndex(fragments: [number, number][], targetSeconds: number): number {
    let lo = 0;
    let hi = fragments.length - 1;
    let result = 0;

    while (lo <= hi) {
        const mid = (lo + hi) >>> 1;
        if (fragments[mid][0] <= targetSeconds) {
            result = mid;
            lo = mid + 1;
        } else {
            hi = mid - 1;
        }
    }

    return result;
}

function fragmentByteRange(fragments: [number, number][], index: number): [number, number] {
    const startByte = fragments[index][1];
    if (index + 1 < fragments.length) {
        return [startByte, fragments[index + 1][1] - 1];
    }
    return [startByte, -1];
}

async function fetchFragment(
    videoUrl: string,
    fragments: [number, number][],
    fragIndex: number,
    signal: AbortSignal
): Promise<ArrayBuffer> {
    const [startByte, endByte] = fragmentByteRange(fragments, fragIndex);
    const rangeHeader = endByte === -1 ? `bytes=${startByte}-` : `bytes=${startByte}-${endByte}`;

    let response: Response;
    try {
        response = await fetch(videoUrl, {
            headers: { Range: rangeHeader },
            signal,
        });
    } catch (error) {
        throw asRetryablePlaybackError("fragment", "Fragment fetch failed", error);
    }

    ensureFetchOk(response, "fragment", "Fragment fetch");
    return response.arrayBuffer();
}

function waitForUpdateEnd(sourceBuffer: SourceBuffer, signal: AbortSignal): Promise<void> {
    return new Promise((resolve, reject) => {
        if (signal.aborted) {
            reject(abortReason(signal));
            return;
        }

        const onUpdateEnd = () => {
            cleanup();
            resolve();
        };

        const onError = () => {
            cleanup();
            reject(new PlaybackError("SourceBuffer error during append"));
        };

        const onAbort = () => {
            cleanup();
            if (sourceBuffer.updating) {
                sourceBuffer.abort();
            }
            reject(abortReason(signal));
        };

        const cleanup = () => {
            sourceBuffer.removeEventListener("updateend", onUpdateEnd);
            sourceBuffer.removeEventListener("error", onError);
            signal.removeEventListener("abort", onAbort);
        };

        sourceBuffer.addEventListener("updateend", onUpdateEnd);
        sourceBuffer.addEventListener("error", onError);
        signal.addEventListener("abort", onAbort);
    });
}

/**
 * Attaches a MediaSource to `video` and loads the clip that starts at
 * `startSeconds` and runs for `durationSeconds`. Resolves once the first
 * fragment is buffered; the rest streams in the background. The returned
 * cleanup detaches the MediaSource and must be called before the element is
 * reused.
 */
export async function loadIntoVideo(
    video: HTMLVideoElement,
    videoUrl: string,
    indexUrl: string,
    startSeconds: number,
    durationSeconds: number,
    signal: AbortSignal
): Promise<{ cleanup: () => void }> {
    let index = indexCache.get(indexUrl);
    if (!index) {
        try {
            const response = await fetch(indexUrl, { signal });
            ensureFetchOk(response, "index", "Index fetch");
            index = (await response.json()) as VideoIndex;
            indexCache.set(indexUrl, index);
        } catch (error) {
            // A malformed index body will not parse any better on a retry.
            if (error instanceof SyntaxError) {
                throw new PlaybackError(`Index parse failed: ${error.message}`);
            }
            throw asRetryablePlaybackError("index", "Index fetch failed", error);
        }
    }

    const fragments = index.fragments;
    const startFragIdx = findFragmentIndex(fragments, startSeconds);
    const endTime = startSeconds + durationSeconds;
    const endFragIdx = findFragmentIndex(fragments, endTime);

    let initData = initCache.get(videoUrl);
    if (!initData) {
        try {
            const response = await fetch(videoUrl, {
                headers: { Range: `bytes=0-${index.init_end}` },
                signal,
            });
            ensureFetchOk(response, "init", "Init segment fetch");
            initData = await response.arrayBuffer();
            initCache.set(videoUrl, initData);
        } catch (error) {
            throw asRetryablePlaybackError("init", "Init segment fetch failed", error);
        }
    }

    const mediaSource = new MediaSource();
    const objectUrl = URL.createObjectURL(mediaSource);

    let sourceBuffer: SourceBuffer | null = null;
    let cleaned = false;

    const cleanup = () => {
        if (cleaned) return;
        cleaned = true;

        try {
            if (sourceBuffer && mediaSource.readyState === "open" && sourceBuffer.updating) {
                sourceBuffer.abort();
            }
        } catch {
            // Ignore — SourceBuffer may already be removed
        }

        try {
            if (mediaSource.readyState === "open") {
                mediaSource.endOfStream();
            }
        } catch {
            // Ignore — may already be ended
        }

        URL.revokeObjectURL(objectUrl);
        video.removeAttribute("src");
    };

    try {
        video.src = objectUrl;

        await new Promise<void>((resolve, reject) => {
            if (signal.aborted) {
                reject(abortReason(signal));
                return;
            }

            const onOpen = () => {
                mediaSource.removeEventListener("sourceopen", onOpen);
                signal.removeEventListener("abort", onAbort);
                resolve();
            };

            const onAbort = () => {
                mediaSource.removeEventListener("sourceopen", onOpen);
                signal.removeEventListener("abort", onAbort);
                reject(abortReason(signal));
            };

            mediaSource.addEventListener("sourceopen", onOpen);
            signal.addEventListener("abort", onAbort);
        });

        sourceBuffer = mediaSource.addSourceBuffer(`video/mp4; codecs="${index.codec}"`);

        sourceBuffer.appendBuffer(initData);
        await waitForUpdateEnd(sourceBuffer, signal);

        let firstFragmentData: ArrayBuffer;
        try {
            firstFragmentData = await fetchFragment(videoUrl, fragments, startFragIdx, signal);
        } catch (error) {
            throw asRetryablePlaybackError("fragment", "First fragment fetch failed", error);
        }

        sourceBuffer.appendBuffer(firstFragmentData);
        await waitForUpdateEnd(sourceBuffer, signal);

        video.currentTime = startSeconds;
    } catch (error) {
        cleanup();
        throw error;
    }

    const remainingStart = startFragIdx + 1;
    const remainingEnd = endFragIdx;

    if (remainingStart <= remainingEnd) {
        void (async () => {
            for (let index = remainingStart; index <= remainingEnd; index += 1) {
                if (signal.aborted || cleaned) return;

                try {
                    const fragmentData = await fetchFragment(videoUrl, fragments, index, signal);
                    if (signal.aborted || cleaned) return;

                    sourceBuffer!.appendBuffer(fragmentData);
                    await waitForUpdateEnd(sourceBuffer!, signal);
                } catch (error) {
                    if (isAbortError(error) || cleaned) {
                        return;
                    }
                    console.error(`[mse] Background fragment [${index}] failed:`, error);
                    return;
                }
            }

            if (!signal.aborted && !cleaned && mediaSource.readyState === "open") {
                try {
                    mediaSource.endOfStream();
                } catch {
                    // Ignore — may already be ended
                }
            }
        })();
    } else if (mediaSource.readyState === "open") {
        try {
            mediaSource.endOfStream();
        } catch {
            // Ignore
        }
    }

    return { cleanup };
}
