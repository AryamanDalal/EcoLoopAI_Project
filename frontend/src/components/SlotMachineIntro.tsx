"use client";

// Slot machine intro overlay for /background-player. Plays on every visit / reload.
//
// The slot keeps pulling the lever and landing on mismatched whales while the
// background video is still buffering. When the parent flips `ready` to true
// (video actually playing), the next spin is rigged to match, the machine
// scales up for a "zoom-in" moment, and the overlay cross-fades out —
// revealing the already-playing video underneath.
//
// A 12-second safety cap (~4 visible mismatched spins) still force-fades the
// overlay so the existing "Background Video" / error card can surface if the
// video never loads.
//
// Implementation notes:
// - No sessionStorage gate: the slot intentionally plays on every visit.
// - Reels are populated in useLayoutEffect so the first paint already has a
//   full machine, with no empty-chrome flash.
// - useSafeLayoutEffect falls back to useEffect on the server render so
//   Next.js SSR doesn't warn.

import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { WHALE_SPECIES, resolveColor, type WhaleSpecies } from "@/lib/whaleData";

const REEL_COUNT = 3;
const SVG_NS = "http://www.w3.org/2000/svg";

const TIMING = { lock0: 700, lock1: 1100, lock2: 1500 };
// Per-attempt cycle is ~1.5s of spin + MISMATCH_HOLD_MS of linger. Sized so
// exactly 4 complete mismatches fit inside MAX_HOLD_MS before we force-fade.
const MISMATCH_HOLD_MS = 1500;
const JACKPOT_HOLD_MS = 500; // pause on the match before the zoom + fade
const ZOOM_FADE_MS = 850; // concurrent scale-up + opacity fade
const MAX_HOLD_MS = 12000;

const useSafeLayoutEffect = typeof window !== "undefined" ? useLayoutEffect : useEffect;

function svgEl<K extends keyof SVGElementTagNameMap>(
    name: K,
    attrs: Record<string, string | number> = {}
): SVGElementTagNameMap[K] {
    const el = document.createElementNS(SVG_NS, name);
    Object.entries(attrs).forEach(([key, value]) => {
        el.setAttribute(key, String(value));
    });
    return el;
}

function buildReelSvgNode(species: WhaleSpecies): SVGSVGElement {
    const svg = svgEl("svg", { viewBox: "0 0 220 150", xmlns: SVG_NS });

    const defs = svgEl("defs");
    const filter = svgEl("filter", {
        id: `rough-${species.id}`,
        x: "-10%",
        y: "-10%",
        width: "120%",
        height: "120%",
    });
    filter.appendChild(
        svgEl("feTurbulence", {
            type: "fractalNoise",
            baseFrequency: "0.9",
            numOctaves: "2",
            seed: species.id.charCodeAt(0),
        })
    );
    filter.appendChild(svgEl("feDisplacementMap", { in: "SourceGraphic", scale: "1.1" }));
    defs.appendChild(filter);
    svg.appendChild(defs);

    svg.appendChild(
        svgEl("ellipse", {
            cx: "110",
            cy: "78",
            rx: "96",
            ry: "42",
            fill: species.color,
            "fill-opacity": "0.08",
        })
    );

    const g = svgEl("g", {
        transform: "translate(10,10)",
        filter: `url(#rough-${species.id})`,
    });

    species.strokes.forEach((st) => {
        if (st.role === "eye-dot" && st.eye) {
            g.appendChild(
                svgEl("circle", {
                    cx: st.eye.x,
                    cy: st.eye.y,
                    r: "2",
                    fill: species.accent,
                })
            );
            return;
        }
        const stroke = st.stroke === "none" ? "none" : resolveColor(st.stroke, species);
        const fill = st.fill
            ? resolveColor(st.fill === "self-accent" ? species.accent : st.fill, species)
            : "none";
        const fillOp = st.fillOp ?? 0;
        const op = st.op ?? 1;
        const w = st.w ?? 1.5;
        g.appendChild(
            svgEl("path", {
                d: st.d ?? "",
                fill,
                "fill-opacity": fillOp,
                stroke,
                "stroke-width": w,
                "stroke-opacity": op,
                "stroke-linecap": "round",
                "stroke-linejoin": "round",
            })
        );
    });
    svg.appendChild(g);

    const label = svgEl("text", {
        x: "110",
        y: "142",
        "font-family": "Caveat, cursive",
        "font-size": "14",
        fill: species.accent,
        "fill-opacity": "0.6",
        "text-anchor": "middle",
    });
    label.textContent = species.name;
    svg.appendChild(label);

    return svg;
}

interface Props {
    onComplete?: () => void;
    /**
     * When true, the next spin is rigged to land on a matching jackpot and the
     * overlay will fade out. While false, the slot keeps pulling the lever and
     * showing random mismatches so the loading state never peeks through.
     */
    ready?: boolean;
}

export default function SlotMachineIntro({ onComplete, ready = false }: Props) {
    const [active, setActive] = useState(true);
    const [fading, setFading] = useState(false);
    const [matched, setMatched] = useState(false);
    // `populated` gates the overlay's visibility until the reels are filled.
    // The SSR'd HTML renders empty strips during Next.js hydration (~600ms in
    // dev, <150ms in prod), and we don't want that empty machine flashing in.
    const [populated, setPopulated] = useState(false);
    const onCompleteRef = useRef(onComplete);
    const readyRef = useRef(ready);

    useEffect(() => {
        onCompleteRef.current = onComplete;
    }, [onComplete]);
    useEffect(() => {
        readyRef.current = ready;
    }, [ready]);

    const ledBarRef = useRef<HTMLDivElement | null>(null);
    const leverRef = useRef<HTMLDivElement | null>(null);
    const reelRefs: Array<React.RefObject<HTMLDivElement | null>> = [
        useRef<HTMLDivElement | null>(null),
        useRef<HTMLDivElement | null>(null),
        useRef<HTMLDivElement | null>(null),
    ];
    const stripRefs: Array<React.RefObject<HTMLDivElement | null>> = [
        useRef<HTMLDivElement | null>(null),
        useRef<HTMLDivElement | null>(null),
        useRef<HTMLDivElement | null>(null),
    ];

    useSafeLayoutEffect(() => {
        let stopped = false;
        const timers: number[] = [];
        const rafs: number[] = [];

        const timer = (fn: () => void, ms: number): number => {
            const id = window.setTimeout(() => {
                if (!stopped) fn();
            }, ms);
            timers.push(id);
            return id;
        };
        const raf = (fn: FrameRequestCallback): number => {
            const id = requestAnimationFrame(fn);
            rafs.push(id);
            return id;
        };
        const sleep = (ms: number) => new Promise<void>((r) => timer(r, ms));

        const clearAll = () => {
            timers.forEach((id) => window.clearTimeout(id));
            rafs.forEach((id) => cancelAnimationFrame(id));
            timers.length = 0;
            rafs.length = 0;
        };

        const speciesIds = WHALE_SPECIES.map((sp) => sp.id);
        const speciesById: Record<string, WhaleSpecies> = Object.fromEntries(
            WHALE_SPECIES.map((sp) => [sp.id, sp])
        );

        const pickRandomId = (exclude: Set<string> = new Set()): string => {
            const pool = speciesIds.filter((id) => !exclude.has(id));
            return pool[Math.floor(Math.random() * pool.length)] ?? speciesIds[0];
        };

        // Three distinct species, one per reel — guarantees a visible mismatch.
        const pickMismatchedLandings = (): [string, string, string] => {
            const taken = new Set<string>();
            const out: string[] = [];
            for (let i = 0; i < REEL_COUNT; i++) {
                const id = pickRandomId(taken);
                taken.add(id);
                out.push(id);
            }
            return out as [string, string, string];
        };

        // Generate nine filler card IDs for one reel, avoiding immediate
        // repeats and avoiding placing the landing whale right before its
        // own final card (so the lock still feels like a "click" into place).
        const makeFiller = (landingId: string, length = 9): string[] => {
            const out: string[] = [];
            let prev: string | null = null;
            for (let i = 0; i < length; i++) {
                const exclude = new Set<string>();
                if (prev) exclude.add(prev);
                if (i === length - 1) exclude.add(landingId);
                const id = pickRandomId(exclude);
                out.push(id);
                prev = id;
            }
            return out;
        };

        const populateReel = (reelIdx: number, landingId: string) => {
            const strip = stripRefs[reelIdx].current;
            const reel = reelRefs[reelIdx].current;
            if (!strip || !reel) return;
            const h = reel.clientHeight;
            const order = [...makeFiller(landingId), landingId];
            const species = order.map((id) => speciesById[id]).filter(Boolean);

            while (strip.firstChild) strip.removeChild(strip.firstChild);
            species.forEach((sp) => {
                const card = document.createElement("div");
                card.className = "slot-reel__card";
                card.style.height = `${h}px`;
                card.appendChild(buildReelSvgNode(sp));
                strip.appendChild(card);
            });

            strip.style.transform = `translateY(${-reelIdx * h}px)`;
            strip.dataset.finalOffset = String(-(species.length - 1) * h);
            strip.dataset.cardH = String(h);
            strip.dataset.nCards = String(species.length);
        };

        const pullLever = () => {
            const lever = leverRef.current;
            if (!lever) return;
            lever.classList.add("slot-lever--pulled");
            timer(() => lever.classList.remove("slot-lever--pulled"), 500);
        };

        // LED chase that loops for the full overlay lifetime.
        const startLedLoop = () => {
            const bar = ledBarRef.current;
            if (!bar) return;
            while (bar.firstChild) bar.removeChild(bar.firstChild);
            const N = 16;
            for (let i = 0; i < N; i++) {
                const led = document.createElement("div");
                led.className = "slot-led";
                bar.appendChild(led);
            }
            const leds = Array.from(bar.querySelectorAll<HTMLDivElement>(".slot-led"));
            const t0 = performance.now();
            const ledTick = (now: number) => {
                if (stopped) return;
                const t = (now - t0) / 1000; // one full chase per ~800ms
                leds.forEach((led, i) => {
                    const onLeft = Math.floor(t * 20) % N === i;
                    const onRight = Math.floor(t * 20) % N === N - 1 - i;
                    led.classList.toggle("slot-led--on", onLeft || onRight);
                });
                raf(ledTick);
            };
            raf(ledTick);
        };

        // Spin a single reel from its current position to its stored finalOffset.
        const animateReel = (reelIdx: number, startDelay: number, spinDuration: number) =>
            new Promise<void>((resolve) => {
                const strip = stripRefs[reelIdx].current;
                const reel = reelRefs[reelIdx].current;
                if (!strip || !reel) {
                    resolve();
                    return;
                }
                const cardH = parseFloat(strip.dataset.cardH ?? "0");
                const nCards = parseInt(strip.dataset.nCards ?? "0", 10);
                const finalY = parseFloat(strip.dataset.finalOffset ?? "0");
                const t0 = performance.now() + startDelay;
                const tickPhaseEnd = t0 + spinDuration * 0.7;
                const easeEnd = t0 + spinDuration;

                const tick = (now: number) => {
                    if (stopped) {
                        resolve();
                        return;
                    }
                    if (now < t0) {
                        raf(tick);
                        return;
                    }
                    if (now < tickPhaseEnd) {
                        const elapsed = now - t0;
                        const speed = 2.2;
                        const stepIndex = Math.floor(elapsed / (1000 / (speed * 10)));
                        const y = -(stepIndex % nCards) * cardH;
                        strip.style.transform = `translateY(${y}px)`;
                        raf(tick);
                    } else if (now < easeEnd) {
                        const p = (now - tickPhaseEnd) / (easeEnd - tickPhaseEnd);
                        const eased = 1 - Math.pow(1 - p, 3);
                        const startY = -((nCards - 3) * cardH);
                        const y = startY + (finalY - startY) * eased;
                        strip.style.transform = `translateY(${y}px)`;
                        raf(tick);
                    } else {
                        strip.style.transform = `translateY(${finalY}px)`;
                        reel.classList.add("slot-reel__window--locked");
                        strip.animate(
                            [
                                { transform: `translateY(${finalY + 6}px)` },
                                { transform: `translateY(${finalY - 2}px)` },
                                { transform: `translateY(${finalY}px)` },
                            ],
                            { duration: 180, easing: "ease-out" }
                        );
                        resolve();
                    }
                };
                raf(tick);
            });

        // Reset all reels to the "not locked" visual state for the next pull.
        const resetLockState = () => {
            reelRefs.forEach((r) => r.current?.classList.remove("slot-reel__window--locked"));
        };

        // Run a single attempt with the given landing IDs (one per reel).
        // Resolves once all three reels have locked.
        const runAttempt = async (landingIds: [string, string, string]) => {
            resetLockState();
            for (let r = 0; r < REEL_COUNT; r++) {
                populateReel(r, landingIds[r]);
            }
            pullLever();
            await Promise.all([
                animateReel(0, 40, Math.max(300, TIMING.lock0 - 40)),
                animateReel(1, 40, Math.max(300, TIMING.lock1 - 40)),
                animateReel(2, 40, Math.max(300, TIMING.lock2 - 40)),
            ]);
        };

        // Pre-populate reels synchronously so the overlay never paints empty.
        // `run()` below will re-populate on each attempt with fresh landings.
        const initialLandings = pickMismatchedLandings();
        for (let r = 0; r < REEL_COUNT; r++) {
            populateReel(r, initialLandings[r]);
        }
        setPopulated(true);

        const run = async () => {
            startLedLoop();
            const tStart = performance.now();
            let won = false;

            while (!stopped) {
                const elapsed = performance.now() - tStart;
                if (elapsed >= MAX_HOLD_MS) break;

                const canWin = readyRef.current;
                let landingIds: [string, string, string];
                if (canWin) {
                    const winnerId = pickRandomId();
                    landingIds = [winnerId, winnerId, winnerId];
                } else {
                    landingIds = pickMismatchedLandings();
                }

                await runAttempt(landingIds);
                if (stopped) return;

                if (canWin) {
                    won = true;
                    await sleep(JACKPOT_HOLD_MS);
                    break;
                }

                // Show the mismatch for a beat, then pull again.
                await sleep(MISMATCH_HOLD_MS);
            }
            if (stopped) return;

            // On a win: scale the machine up while the whole overlay fades out,
            // so the transition reads as a zoom-into-the-video. On timeout:
            // straight fade so the loading / error card underneath can surface.
            if (won) {
                setMatched(true);
            }
            setFading(true);
            timer(() => {
                if (stopped) return;
                onCompleteRef.current?.();
                setActive(false);
            }, ZOOM_FADE_MS);
        };

        run();

        return () => {
            stopped = true;
            clearAll();
        };
    }, []);

    if (!active) return null;

    const overlayClasses = [
        "slot-intro",
        populated ? "slot-intro--ready" : "",
        fading ? "slot-intro--fading" : "",
        matched ? "slot-intro--matched" : "",
    ]
        .filter(Boolean)
        .join(" ");

    return (
        <div className={overlayClasses} aria-hidden={fading || undefined} role="presentation">
            <div className="slot-machine">
                <div className="slot-machine__frame" aria-hidden="true" />
                <div className="slot-machine__label">Whale Spin</div>
                <div className="slot-machine__led-bar" ref={ledBarRef} />
                <div className="slot-machine__reels">
                    {[0, 1, 2].map((i) => (
                        <div key={i} className="slot-reel__window" ref={reelRefs[i]}>
                            <div className="slot-reel__strip" ref={stripRefs[i]} />
                        </div>
                    ))}
                </div>
                <div className="slot-machine__lever" ref={leverRef} aria-hidden="true">
                    <div className="slot-machine__lever-arm" />
                    <div className="slot-machine__lever-knob" />
                </div>
            </div>
        </div>
    );
}
