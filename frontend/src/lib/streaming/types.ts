// Shared shapes for the background video pipeline: the static manifest and
// per-video fragment index produced by the encoding script, and the
// postMessage protocol between BackgroundVideoPlayer and timing-worker.ts.
// This module is imported by both the main thread and the worker, so it must
// stay type-only with no runtime code or DOM/worker-specific globals.

export interface Video {
    id: string;
    filename: string;
    duration_seconds: number;
    index_file: string;
}

export interface Manifest {
    base_url: string;
    videos: Video[];
}

/** One playable clip: which video, where its slot starts, and where to actually start playing. */
export interface QueueEntry {
    videoId: string;
    videoUrl: string;
    indexUrl: string;
    clipStartSeconds: number;
    startSeconds: number;
}

export interface VideoIndex {
    init_end: number;
    codec: string;
    duration_seconds: number;
    fragments: [number, number][]; // [timestamp, byte_offset][]
}

/** Messages sent from the main thread to the worker */
export type WorkerInMessage =
    | { type: "init"; videos: Video[]; baseUrl: string }
    | { type: "request" };

/** Messages sent from the worker to the main thread */
export type WorkerOutMessage = {
    type: "queue";
    queue: [QueueEntry, QueueEntry, QueueEntry];
};
