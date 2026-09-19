// Timing worker: runs on a background thread, immune to the main-thread timer
// throttling browsers apply to hidden tabs, so slot changes stay on schedule.
//
// It owns all playback knowledge: the slot clock, the slot -> (video, start)
// mapping, and a three-entry queue (current, next, next+1) it posts to the main
// thread. The mapping is a pure function of wall-clock time since EPOCH, so
// every viewer sees the same clip at the same moment and a reload lands
// mid-clip rather than restarting. BackgroundVideoPlayer never computes slots
// itself; it only follows the queue it receives.

import type { Video, QueueEntry, WorkerInMessage, WorkerOutMessage } from "./types";

const SLOT_DURATION = 30; // seconds
const EPOCH = new Date("2026-01-01T00:00:00Z").getTime();
const TICK_INTERVAL_MS = 250;

let videos: Video[] = [];
let baseUrl = "";
let lastSlotIndex = -1;
let queue: [QueueEntry, QueueEntry, QueueEntry] | null = null;
let tickTimer: ReturnType<typeof setInterval> | null = null;

// Knuth multiplicative hash: cheap, and well distributed over consecutive slot
// indices so neighbouring slots do not pick neighbouring videos.
function deterministicHash(n: number): number {
    return Math.abs((n * 2654435761) | 0);
}

function slotClock(timestamp: number): { slotIndex: number; offset: number } {
    const elapsed = (timestamp - EPOCH) / 1000;
    return {
        slotIndex: Math.floor(elapsed / SLOT_DURATION),
        offset: elapsed % SLOT_DURATION,
    };
}

function slotMapping(slotIndex: number): { video: Video; start: number } {
    const video = videos[deterministicHash(slotIndex) % videos.length];
    const maxStart = video.duration_seconds - SLOT_DURATION;
    // A second, differently-seeded hash keeps the start offset independent of
    // the video choice; 7919 is just a prime that decorrelates the two.
    const start = maxStart > 0 ? deterministicHash(slotIndex * 7919) % (maxStart + 1) : 0;
    return { video, start };
}

function toEntry(
    video: Video,
    clipStartSeconds: number,
    startSeconds: number = clipStartSeconds
): QueueEntry {
    return {
        videoId: video.id,
        videoUrl: `${baseUrl}/${video.filename}`,
        indexUrl: `${baseUrl}/${video.index_file}`,
        clipStartSeconds,
        startSeconds,
    };
}

function buildQueue(slotIndex: number, offset: number): void {
    lastSlotIndex = slotIndex;
    const current = slotMapping(slotIndex);
    const next = slotMapping(slotIndex + 1);
    const afterNext = slotMapping(slotIndex + 2);
    queue = [
        toEntry(current.video, current.start, current.start + offset),
        toEntry(next.video, next.start),
        toEntry(afterNext.video, afterNext.start),
    ];
}

function advanceQueue(slotIndex: number): void {
    if (!queue) return;
    lastSlotIndex = slotIndex;
    const afterNext = slotMapping(slotIndex + 2);
    queue = [queue[1], queue[2], toEntry(afterNext.video, afterNext.start)];
}

function sendQueue(): void {
    if (!queue) return;
    const msg: WorkerOutMessage = { type: "queue", queue };
    self.postMessage(msg);
}

function tick(): void {
    const { slotIndex, offset } = slotClock(Date.now());
    if (slotIndex !== lastSlotIndex) {
        if (slotIndex - lastSlotIndex > 1) {
            // Jumped several slots (the machine slept): rebuild instead of advancing.
            buildQueue(slotIndex, offset);
        } else {
            advanceQueue(slotIndex);
        }
        sendQueue();
    }
}

self.onmessage = (e: MessageEvent<WorkerInMessage>) => {
    const msg = e.data;

    switch (msg.type) {
        case "init": {
            videos = msg.videos;
            baseUrl = msg.baseUrl;

            const { slotIndex, offset } = slotClock(Date.now());
            buildQueue(slotIndex, offset);
            sendQueue();

            if (tickTimer) clearInterval(tickTimer);
            tickTimer = setInterval(tick, TICK_INTERVAL_MS);
            break;
        }

        case "request": {
            // Main thread asks "what should I be playing?"
            const { slotIndex, offset } = slotClock(Date.now());
            buildQueue(slotIndex, offset);
            sendQueue();
            break;
        }
    }
};
