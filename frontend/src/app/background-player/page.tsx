"use client";

// Full-screen demo of BackgroundVideoPlayer streaming from the video CDN, with a
// slot-machine intro that plays until the first frame is ready. "Hide" removes
// the page chrome for an unobstructed view; hidden chrome is made `inert` so it
// is neither focusable nor announced while invisible.

import { useEffect, useRef, useState } from "react";
import BackgroundVideoPlayer, { type PlaybackStatus } from "@/components/BackgroundVideoPlayer";
import SlotMachineIntro from "@/components/SlotMachineIntro";
import { useRouter } from "next/navigation";
import { NavLinkBar } from "@/components/organisms/NavLinkBar";

const REVEAL_MS = 5000;

// Public CDN base URL that hosts the fragmented-MP4 manifest + segments consumed by
// BackgroundVideoPlayer. Configurable via env so this demo isn't tied to one bucket;
// see .env.example for the documented default (a public, read-only R2 endpoint).
const VIDEO_CDN_BASE_URL =
    process.env.NEXT_PUBLIC_VIDEO_CDN_BASE_URL ??
    "https://pub-72f44d635ff1413c996e326bfdeaaf5f.r2.dev";

export default function BackgroundPlayerPage() {
    const router = useRouter();
    const [videoStatus, setVideoStatus] = useState<PlaybackStatus>("loading");
    const [introActive, setIntroActive] = useState(true);
    const [chromeHidden, setChromeHidden] = useState(false);
    const [toggleRevealed, setToggleRevealed] = useState(true);
    const revealTimerRef = useRef<number | null>(null);

    // In "hidden" mode, show the toggle button for 5s whenever the mouse moves.
    useEffect(() => {
        if (!chromeHidden) {
            if (revealTimerRef.current) {
                window.clearTimeout(revealTimerRef.current);
                revealTimerRef.current = null;
            }
            setToggleRevealed(true);
            return;
        }

        const handleMove = () => {
            setToggleRevealed(true);
            if (revealTimerRef.current) window.clearTimeout(revealTimerRef.current);
            revealTimerRef.current = window.setTimeout(() => {
                setToggleRevealed(false);
                revealTimerRef.current = null;
            }, REVEAL_MS);
        };

        // Kick off the initial 5s reveal so users see the button right after hiding.
        handleMove();
        window.addEventListener("mousemove", handleMove);
        return () => {
            window.removeEventListener("mousemove", handleMove);
            if (revealTimerRef.current) {
                window.clearTimeout(revealTimerRef.current);
                revealTimerRef.current = null;
            }
        };
    }, [chromeHidden]);

    const toggleChrome = () => setChromeHidden((prev) => !prev);

    return (
        <main className="relative min-h-screen">
            <header
                className={`fixed inset-x-0 top-0 z-40 transition-opacity duration-300 ${
                    chromeHidden ? "pointer-events-none opacity-0" : "opacity-100"
                }`}
                inert={chromeHidden || undefined}
            >
                <NavLinkBar />
            </header>

            <BackgroundVideoPlayer
                manifestUrl={`${VIDEO_CDN_BASE_URL}/video/manifest.json`}
                overlayOpacity={0.22}
                onPlaybackStateChange={setVideoStatus}
            />

            {introActive && (
                <SlotMachineIntro
                    ready={videoStatus === "playing"}
                    onComplete={() => setIntroActive(false)}
                />
            )}

            <div
                className={`relative z-10 flex min-h-screen items-center justify-center px-6 transition-opacity duration-700 ${
                    videoStatus === "playing" ? "pointer-events-none opacity-0" : "opacity-100"
                }`}
            >
                <div className="max-w-2xl rounded-3xl border border-white/15 bg-black/30 px-6 py-6 text-center backdrop-blur-sm">
                    <h1 className="text-2xl font-semibold text-white md:text-4xl">
                        {videoStatus === "error" ? "Video Unavailable" : "Background Video"}
                    </h1>
                    <p className="mt-3 text-sm leading-relaxed text-white/80 md:text-base">
                        {videoStatus === "error"
                            ? "The background video could not be loaded."
                            : "Loading video..."}
                    </p>
                </div>
            </div>

            <button
                type="button"
                onClick={() => {
                    if (window.history.length > 1) {
                        router.back();
                    } else {
                        router.push("/");
                    }
                }}
                className={`fixed top-24 left-6 z-50 flex items-center gap-2 rounded-full border border-white/20 bg-black/40 px-4 py-2 text-sm text-white backdrop-blur transition hover:bg-black/60 ${
                    chromeHidden ? "pointer-events-none opacity-0" : "opacity-100"
                }`}
                inert={chromeHidden || undefined}
            >
                <svg viewBox="0 0 24 24" width="16" height="16" fill="none">
                    <path
                        d="M19 12H5M12 19l-7-7 7-7"
                        stroke="currentColor"
                        strokeWidth="2"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                    />
                </svg>
                Back
            </button>

            <button
                type="button"
                onClick={toggleChrome}
                aria-pressed={chromeHidden}
                className={`fixed top-24 right-6 z-50 rounded-full border border-white/20 bg-black/40 px-4 py-2 text-sm font-medium text-white backdrop-blur transition hover:bg-black/60 ${
                    toggleRevealed ? "opacity-100" : "pointer-events-none opacity-0"
                }`}
            >
                {chromeHidden ? "Unhide" : "Hide"}
            </button>
        </main>
    );
}
