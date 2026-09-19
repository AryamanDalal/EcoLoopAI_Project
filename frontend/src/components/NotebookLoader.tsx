"use client";

// Per-species notebook sketch loop shown while an image generates. Flips a page,
// writes the species name, draws the outline / features / hatching / texture, fills
// the color wash, holds briefly, then flips to the next species. Everything is
// drawn imperatively into one <svg> via refs inside a single effect, because the
// stroke animation drives hundreds of style updates per second and React re-renders
// would be far too slow.

import { useEffect, useRef } from "react";
import {
    WHALE_SPECIES,
    WHALE_FACTS,
    resolveColor,
    type WhaleSpecies,
    type StrokeSpec,
} from "@/lib/whaleData";

const SVG_NS = "http://www.w3.org/2000/svg";

const PHASE = {
    outline: new Set([
        "body-line",
        "tail",
        "pec",
        "dorsal",
        "dorsal-knuckles",
        "dorsal-ridge",
        "melon",
        "head-front",
        "rostrum",
        "point",
    ]),
    feature: new Set([
        "eye-dot",
        "mouth",
        "belly",
        "blow",
        "jaw-line",
        "jaw-white",
        "hump",
        "head-top",
        "head-bot",
        "pec-band",
        "chevron",
        "eyepatch",
        "saddle",
        "head-taper",
        "pec-ridge",
        "fluke-ridge",
    ]),
    hatch: new Set([
        "hatch",
        "shade",
        "cross-hatch",
        "flank-hatch",
        "belly-hatch",
        "pec-hatch",
        "tail-hatch",
        "head-hatch",
    ]),
    texture: new Set([
        "knob",
        "pleat",
        "scallop",
        "speckle",
        "tooth",
        "wrinkle",
        "barnacle",
        "crease",
        "fluke-notch",
        "dot",
        "scar",
    ]),
};

function phaseOf(role: string): number {
    if (PHASE.outline.has(role)) return 0;
    if (PHASE.feature.has(role)) return 1;
    if (PHASE.hatch.has(role)) return 2;
    if (PHASE.texture.has(role)) return 3;
    return 1;
}

function strokeDrawMs(role: string): number {
    if (role === "body-line") return 2400;
    if (role === "tail" || role === "pec") return 700;
    if (["dorsal", "dorsal-knuckles", "dorsal-ridge", "melon"].includes(role)) return 550;
    if (["head-front", "rostrum", "point"].includes(role)) return 450;
    if (PHASE.feature.has(role)) return 320;
    if (PHASE.hatch.has(role)) return 160;
    if (PHASE.texture.has(role)) return 110;
    return 260;
}

interface PathItem {
    el: SVGPathElement | SVGCircleElement;
    stroke: StrokeSpec;
    isDot: boolean;
    phase: number;
}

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

function removeAllChildren(node: Node) {
    while (node.firstChild) node.removeChild(node.firstChild);
}

export default function NotebookLoader() {
    const rootRef = useRef<HTMLDivElement | null>(null);
    const svgRef = useRef<SVGSVGElement | null>(null);
    const pencilRef = useRef<HTMLDivElement | null>(null);
    const pageRef = useRef<HTMLDivElement | null>(null);
    const turnPageRef = useRef<HTMLDivElement | null>(null);
    const factRef = useRef<HTMLDivElement | null>(null);
    const badgeRef = useRef<HTMLDivElement | null>(null);

    useEffect(() => {
        let stopped = false;
        const timers: number[] = [];
        let rafId = 0;
        let lastSpeciesId: string | null = null;
        const factHistory = new Map<string, Set<number>>();

        const timer = (fn: () => void, ms: number): number => {
            const id = window.setTimeout(() => {
                if (!stopped) fn();
            }, ms);
            timers.push(id);
            return id;
        };

        const clearAll = () => {
            timers.forEach((id) => window.clearTimeout(id));
            timers.length = 0;
            if (rafId) {
                cancelAnimationFrame(rafId);
                rafId = 0;
            }
        };

        const pickFact = (speciesId: string): string => {
            const pool = WHALE_FACTS[speciesId] ?? [];
            if (pool.length === 0) return "";
            let seen = factHistory.get(speciesId);
            if (!seen) {
                seen = new Set();
                factHistory.set(speciesId, seen);
            }
            if (seen.size >= pool.length) seen.clear();
            let idx: number;
            do {
                idx = Math.floor(Math.random() * pool.length);
            } while (seen.has(idx));
            seen.add(idx);
            return pool[idx];
        };

        const pickSpecies = (): WhaleSpecies => {
            let sp: WhaleSpecies;
            do {
                sp = WHALE_SPECIES[Math.floor(Math.random() * WHALE_SPECIES.length)];
            } while (WHALE_SPECIES.length > 1 && sp.id === lastSpeciesId);
            lastSpeciesId = sp.id;
            return sp;
        };

        const setFactText = (text: string) => {
            const el = factRef.current;
            if (!el) return;
            el.style.transition = "opacity 200ms ease";
            el.style.opacity = "0";
            timer(() => {
                el.textContent = text;
                el.style.opacity = "1";
            }, 200);
        };

        const setBadge = (text: string) => {
            if (badgeRef.current) badgeRef.current.textContent = text;
        };

        const flipPage = (): Promise<void> =>
            new Promise((resolve) => {
                const turn = turnPageRef.current;
                const page = pageRef.current;
                if (!turn || !page) {
                    resolve();
                    return;
                }
                turn.style.opacity = "1";
                turn.style.transition = "none";
                turn.style.transform = "rotateY(0deg)";
                void turn.offsetWidth;
                turn.style.transition = "transform 520ms cubic-bezier(.5,.05,.35,1)";
                turn.style.transform = "rotateY(-172deg)";
                page.style.transition = "opacity 200ms ease";
                page.style.opacity = "0";
                timer(() => {
                    turn.style.opacity = "0";
                    turn.style.transform = "rotateY(0deg)";
                    resolve();
                }, 520);
            });

        type BuildResult = {
            items: PathItem[];
            washLayer: SVGGElement;
            nameClipRect: SVGRectElement;
            nameUnderline: SVGPathElement;
        };

        const buildSketchSvg = (species: WhaleSpecies): BuildResult => {
            const svg = svgRef.current;
            if (!svg) throw new Error("SVG ref missing");
            const sid = species.id;
            removeAllChildren(svg);

            const defs = svgEl("defs");

            const rough = svgEl("filter", {
                id: `nb-rough-${sid}`,
                x: "-10%",
                y: "-10%",
                width: "120%",
                height: "120%",
            });
            rough.appendChild(
                svgEl("feTurbulence", {
                    type: "fractalNoise",
                    baseFrequency: "0.9",
                    numOctaves: "2",
                    seed: sid.charCodeAt(0),
                })
            );
            rough.appendChild(svgEl("feDisplacementMap", { in: "SourceGraphic", scale: "1.3" }));
            defs.appendChild(rough);

            const roughFine = svgEl("filter", {
                id: `nb-rough-fine-${sid}`,
                x: "-10%",
                y: "-10%",
                width: "120%",
                height: "120%",
            });
            roughFine.appendChild(
                svgEl("feTurbulence", {
                    type: "fractalNoise",
                    baseFrequency: "1.2",
                    numOctaves: "2",
                    seed: sid.charCodeAt(0) + 7,
                })
            );
            roughFine.appendChild(
                svgEl("feDisplacementMap", { in: "SourceGraphic", scale: "0.7" })
            );
            defs.appendChild(roughFine);

            const bodyD = species.strokes.find((s) => s.role === "body-line")?.d ?? "M 0,0 Z";
            const tailD = species.strokes.find((s) => s.role === "tail")?.d ?? "";

            const clip = svgEl("clipPath", { id: `nb-clip-${sid}` });
            clip.appendChild(svgEl("path", { d: bodyD }));
            if (tailD) clip.appendChild(svgEl("path", { d: tailD }));
            defs.appendChild(clip);

            svg.appendChild(defs);

            const g = svgEl("g", { transform: "translate(10,0)" });
            svg.appendChild(g);

            // Layer 1: color wash (clipped, starts invisible)
            const washLayer = svgEl("g", { "clip-path": `url(#nb-clip-${sid})` });
            washLayer.style.opacity = "0";
            g.appendChild(washLayer);

            washLayer.appendChild(
                svgEl("path", {
                    d: bodyD,
                    fill: species.color,
                    "fill-opacity": "0.55",
                    stroke: "none",
                })
            );
            washLayer.appendChild(
                svgEl("ellipse", {
                    cx: "100",
                    cy: "98",
                    rx: "130",
                    ry: "22",
                    fill: species.belly,
                    "fill-opacity": "0.85",
                })
            );
            washLayer.appendChild(
                svgEl("ellipse", {
                    cx: "100",
                    cy: "52",
                    rx: "120",
                    ry: "18",
                    fill: species.accent,
                    "fill-opacity": "0.28",
                })
            );

            // Layer 2: hatching (clipped)
            const hatchLayer = svgEl("g", { "clip-path": `url(#nb-clip-${sid})` });
            g.appendChild(hatchLayer);

            // Layer 3: outline + features + texture (unclipped)
            const mainLayer = svgEl("g");
            g.appendChild(mainLayer);

            const strokesSorted = species.strokes
                .slice()
                .sort((a, b) => phaseOf(a.role) - phaseOf(b.role));

            const items: PathItem[] = strokesSorted.map((s) => {
                const parent = PHASE.hatch.has(s.role) ? hatchLayer : mainLayer;

                if (s.role === "eye-dot" && s.eye) {
                    const c = svgEl("circle", {
                        cx: s.eye.x,
                        cy: s.eye.y,
                        r: "2",
                        fill: species.accent,
                    });
                    c.style.opacity = "0";
                    parent.appendChild(c);
                    return { el: c, stroke: s, isDot: true, phase: phaseOf(s.role) };
                }

                const strokeColor =
                    s.stroke && s.stroke !== "none"
                        ? resolveColor(s.stroke, species)
                        : species.accent;
                let w = s.w ?? 1.5;
                let op = s.op ?? 1;
                if (s.stroke === "none") {
                    op = 0.55;
                    w = 1;
                }
                const useFine = PHASE.hatch.has(s.role) || PHASE.texture.has(s.role);
                const p = svgEl("path", {
                    d: s.d ?? "",
                    fill: "none",
                    stroke: strokeColor,
                    "stroke-width": w,
                    "stroke-linecap": "round",
                    "stroke-linejoin": "round",
                    "stroke-opacity": op,
                    filter: `url(#nb-rough-${useFine ? "fine-" : ""}${sid})`,
                });
                parent.appendChild(p);

                try {
                    const len = p.getTotalLength();
                    p.style.strokeDasharray = String(len);
                    p.style.strokeDashoffset = String(len);
                } catch {
                    // some browsers throw for degenerate paths — ignore
                }

                return { el: p, stroke: s, isDot: false, phase: phaseOf(s.role) };
            });

            // Species name with a clip-rect that grows left-to-right
            const nameGroup = svgEl("g");
            svg.appendChild(nameGroup);

            const nameClip = svgEl("clipPath", { id: `nb-name-clip-${sid}` });
            const nameClipRect = svgEl("rect", {
                x: "50",
                y: "130",
                width: "0",
                height: "30",
            });
            nameClip.appendChild(nameClipRect);
            defs.appendChild(nameClip);

            const nameText = svgEl("text", {
                x: "110",
                y: "146",
                "font-family": "Caveat, Kalam, cursive",
                "font-size": "20",
                "font-weight": "500",
                fill: species.accent,
                "fill-opacity": "0.85",
                "text-anchor": "middle",
                "clip-path": `url(#nb-name-clip-${sid})`,
            });
            nameText.textContent = species.name;
            nameGroup.appendChild(nameText);

            const nameUnderline = svgEl("path", {
                d: "M 82,152 Q 110,155 138,152",
                fill: "none",
                stroke: species.accent,
                "stroke-width": "1.1",
                "stroke-opacity": "0.6",
                "stroke-linecap": "round",
                filter: `url(#nb-rough-fine-${sid})`,
            });
            nameGroup.appendChild(nameUnderline);
            try {
                const ulLen = nameUnderline.getTotalLength();
                nameUnderline.style.strokeDasharray = String(ulLen);
                nameUnderline.style.strokeDashoffset = String(ulLen);
            } catch {
                // ignore
            }

            return { items, washLayer, nameClipRect, nameUnderline };
        };

        const positionPencilForPath = (path: SVGPathElement, distanceAlong: number) => {
            const svg = svgRef.current;
            const pencil = pencilRef.current;
            const notebook = rootRef.current;
            if (!svg || !pencil || !notebook) return;
            const pt = path.getPointAtLength(distanceAlong);
            const svgRect = svg.getBoundingClientRect();
            const nbRect = notebook.getBoundingClientRect();
            const px = svgRect.left + (pt.x + 10) * (svgRect.width / 220) - nbRect.left;
            const py = svgRect.top + pt.y * (svgRect.height / 160) - nbRect.top;
            pencil.style.transform = `translate(${px}px, ${py - 7}px) rotate(-18deg)`;
        };

        const positionPencilForName = (fraction: number) => {
            const svg = svgRef.current;
            const pencil = pencilRef.current;
            const notebook = rootRef.current;
            if (!svg || !pencil || !notebook) return;
            const svgRect = svg.getBoundingClientRect();
            const nbRect = notebook.getBoundingClientRect();
            const strokeX = 50 + fraction * 120;
            const strokeY = 150;
            const px = svgRect.left + (strokeX + 10) * (svgRect.width / 220) - nbRect.left;
            const py = svgRect.top + strokeY * (svgRect.height / 160) - nbRect.top;
            pencil.style.transform = `translate(${px}px, ${py - 7}px) rotate(-18deg)`;
        };

        const drawStrokeItem = (it: PathItem): Promise<void> =>
            new Promise((resolve) => {
                if (stopped) {
                    resolve();
                    return;
                }
                if (it.isDot) {
                    const el = it.el as SVGCircleElement;
                    el.style.transition = "opacity 180ms ease";
                    el.style.opacity = "1";
                    timer(resolve, 160);
                    return;
                }
                const p = it.el as SVGPathElement;
                let len = 0;
                try {
                    len = p.getTotalLength();
                } catch {
                    len = 0;
                }
                const dur = strokeDrawMs(it.stroke.role);
                const t0 = performance.now();

                const update = (now: number) => {
                    if (stopped) {
                        resolve();
                        return;
                    }
                    const t = Math.min(1, (now - t0) / dur);
                    const eased = t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
                    if (len > 0) {
                        p.style.strokeDashoffset = String(len * (1 - eased));
                        try {
                            positionPencilForPath(p, len * eased);
                        } catch {
                            // pencil positioning is decorative
                        }
                    }
                    if (t < 1) {
                        if (document.hidden) {
                            window.setTimeout(() => {
                                if (!stopped) update(performance.now());
                            }, 32);
                        } else {
                            rafId = requestAnimationFrame(update);
                        }
                    } else {
                        resolve();
                    }
                };

                if (document.hidden) {
                    window.setTimeout(() => {
                        if (!stopped) update(performance.now());
                    }, 16);
                } else {
                    rafId = requestAnimationFrame(update);
                }
            });

        const animateSpecies = async (species: WhaleSpecies): Promise<void> => {
            const { items, washLayer, nameClipRect, nameUnderline } = buildSketchSvg(species);
            const pencil = pencilRef.current;
            if (pencil) pencil.style.opacity = "1";

            const NAME_DUR = 1300;
            await new Promise<void>((resolve) => {
                const t0 = performance.now();
                const step = (now: number) => {
                    if (stopped) {
                        resolve();
                        return;
                    }
                    const t = Math.min(1, (now - t0) / NAME_DUR);
                    nameClipRect.setAttribute("width", String(120 * t));
                    positionPencilForName(t);
                    if (t < 1) {
                        if (document.hidden) {
                            window.setTimeout(() => step(performance.now()), 32);
                        } else {
                            rafId = requestAnimationFrame(step);
                        }
                    } else {
                        resolve();
                    }
                };
                if (document.hidden) window.setTimeout(() => step(performance.now()), 16);
                else rafId = requestAnimationFrame(step);
            });
            if (stopped) return;

            nameUnderline.style.transition = "stroke-dashoffset 320ms ease";
            requestAnimationFrame(() => {
                nameUnderline.style.strokeDashoffset = "0";
            });
            await new Promise<void>((r) => timer(r, 350));
            if (stopped) return;
            await new Promise<void>((r) => timer(r, 250));
            if (stopped) return;

            const phaseGap = [350, 250, 180, 120];
            let lastPhase = -1;
            for (const it of items) {
                if (stopped) return;
                if (it.phase !== lastPhase) {
                    if (lastPhase >= 0) {
                        await new Promise<void>((r) => timer(r, phaseGap[lastPhase]));
                    }
                    lastPhase = it.phase;
                }
                await drawStrokeItem(it);
            }
            if (stopped) return;

            if (pencil) {
                pencil.style.transition = "opacity 300ms ease";
                pencil.style.opacity = "0";
            }
            washLayer.style.transition = "opacity 900ms ease";
            requestAnimationFrame(() => {
                washLayer.style.opacity = "1";
            });
            await new Promise<void>((r) => timer(r, 1200));
        };

        const runSpeciesCycle = async () => {
            if (stopped) return;
            const sp = pickSpecies();
            await flipPage();
            if (stopped) return;
            if (pageRef.current) pageRef.current.style.opacity = "1";
            if (svgRef.current) removeAllChildren(svgRef.current);
            if (pencilRef.current) pencilRef.current.style.opacity = "0";

            setFactText(pickFact(sp.id));
            setBadge(`sketching · ${sp.name}`);

            await animateSpecies(sp);
            if (stopped) return;
            timer(runSpeciesCycle, 200);
        };

        runSpeciesCycle();

        return () => {
            stopped = true;
            clearAll();
        };
    }, []);

    return (
        <div
            ref={rootRef}
            className="notebook-loader"
            aria-label="Sketching a whale while we generate your image"
        >
            <div className="notebook-loader__badge" ref={badgeRef}>
                sketching
            </div>
            <div className="notebook-loader__book">
                <div className="notebook-loader__page" ref={pageRef}>
                    <svg
                        ref={svgRef}
                        className="notebook-loader__svg"
                        viewBox="0 0 220 160"
                        xmlns={SVG_NS}
                        aria-hidden="true"
                    />
                </div>
                <div className="notebook-loader__turn" ref={turnPageRef} aria-hidden="true" />
                <div className="notebook-loader__pencil" ref={pencilRef} aria-hidden="true">
                    <svg viewBox="0 0 24 24" width="22" height="22">
                        <path
                            d="M3 21l4-1 11.5-11.5a1.5 1.5 0 0 0 0-2.1L17 4.9a1.5 1.5 0 0 0-2.1 0L3.4 16.4 2.5 20.5l.5.5z"
                            fill="#f5d27a"
                            stroke="#6a4a18"
                            strokeWidth="1"
                            strokeLinejoin="round"
                        />
                        <path d="M15.3 5.3l3.4 3.4" stroke="#6a4a18" strokeWidth="1" />
                        <path d="M2.5 20.5l2 .5.5-2" stroke="#6a4a18" strokeWidth="1" fill="none" />
                    </svg>
                </div>
            </div>
            <div className="notebook-loader__fact" ref={factRef} />
        </div>
    );
}
