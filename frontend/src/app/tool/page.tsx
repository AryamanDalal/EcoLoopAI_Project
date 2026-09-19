"use client";

// Image generation tool: a chat-style prompt composer that streams results from
// the backend over SSE (useImageGenerationSSE). Preset tags are appended to the
// prompt as "[tag]" tokens and the chosen species' common name is appended in
// parentheses so the backend can attribute the image to that species. The
// species picker groups SPECIES by `group` (toothed/baleen) rather than by
// hardcoded ids so adding a species to src/data/species.tsx is enough.

import { safeUUID } from "@/lib/uuid";
import Image from "next/image";
import {
    useCallback,
    useEffect,
    useLayoutEffect,
    useMemo,
    useRef,
    useState,
    type KeyboardEvent,
} from "react";
import { NavLinkBar } from "@/components/organisms/NavLinkBar";
import SpeciesList from "@/components/SpeciesList";
import { SPECIES } from "@/data/species";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import NotebookLoader from "@/components/NotebookLoader";
import { ModelSelector } from "@/components/molecules/ModelSelector";
import { useImageGenerationSSE } from "@/hooks/useImageGenerationSSE";

const TAG_GROUPS: Record<string, string[]> = {
    View: ["top-down", "side-view"],
    Context: ["underwater", "open ocean"],
    Behavior: ["breaching", "pods", "calf"],
};

// The page reserves 80px (pt-20) for the fixed NavLinkBar; the chat viewport
// fills the remainder.
const NAV_HEIGHT_PX = 80;

// Within this many px of the bottom the reader counts as "at the bottom" and new
// entries keep scrolling into view.
const STICK_THRESHOLD_PX = 48;

function distanceFromBottom(el: HTMLElement): number {
    return el.scrollHeight - el.scrollTop - el.clientHeight;
}

type ChatMessage = {
    id: string;
    role: "user" | "tool";
    text?: string;
    imageUrl?: string | null;
    ts: number;
};

export default function ToolPage() {
    const [selectedId, setSelectedId] = useState<string | null>(null);
    const selected = useMemo(
        () => SPECIES.find((entry) => entry.id === selectedId) ?? null,
        [selectedId]
    );

    const [prompt, setPrompt] = useState("");
    const [tags, setTags] = useState<string[]>([]);
    const [chat, setChat] = useState<ChatMessage[]>([]);
    const [activeTab, setActiveTab] = useState<null | "tags" | "species" | "model">(null);
    const [selectedModelId, setSelectedModelId] = useState<string | null>(null);

    const { submitGeneration, isGenerating, imageUrl: imageSrc, error } = useImageGenerationSSE();

    const toggleTag = useCallback((tag: string) => {
        setTags((current) =>
            current.includes(tag) ? current.filter((value) => value !== tag) : [...current, tag]
        );
    }, []);

    const composedPrompt = useMemo(() => {
        if (!tags.length) return prompt;
        const suffix = tags.map((tag) => `[${tag}]`).join(" ");
        return prompt ? `${prompt} ${suffix}` : suffix;
    }, [prompt, tags]);

    const finalPrompt = useMemo(
        () => (selected ? `${composedPrompt} (${selected.common})` : composedPrompt),
        [composedPrompt, selected]
    );

    const toothedSpecies = useMemo(() => SPECIES.filter((s) => s.group === "toothed"), []);
    const baleenSpecies = useMemo(() => SPECIES.filter((s) => s.group === "baleen"), []);

    const submitPrompt = useCallback(() => {
        if (!finalPrompt.trim() || isGenerating) return;

        setChat((prev) => [
            ...prev,
            { id: safeUUID(), role: "user", text: finalPrompt, ts: Date.now() },
        ]);
        void submitGeneration({
            prompt: finalPrompt,
            species_name: selected?.common ?? null,
            is_freeform: true,
            lora_model_id: selectedModelId,
        });
        setActiveTab(null);
    }, [finalPrompt, selected, selectedModelId, isGenerating, submitGeneration]);

    const promptRef = useRef<HTMLTextAreaElement | null>(null);
    const autoSize = useCallback(() => {
        const element = promptRef.current;
        if (!element) return;
        element.style.height = "0px";
        element.style.height = `${Math.min(element.scrollHeight, 240)}px`;
    }, []);

    const chatScrollRef = useRef<HTMLDivElement | null>(null);
    const chatListRef = useRef<HTMLDivElement | null>(null);
    const dockRef = useRef<HTMLDivElement | null>(null);
    const [dockHeight, setDockHeight] = useState(0);
    const [stickToBottom, setStickToBottom] = useState(true);
    // True while a scroll we started is still animating, so onChatScroll can tell
    // our own smooth scroll (which passes through "not at bottom" positions) from
    // the user scrolling away. Cleared when the bottom is reached or on timeout.
    const programmaticScrollRef = useRef(false);
    const programmaticScrollTimerRef = useRef<number | null>(null);

    useLayoutEffect(() => {
        const node = dockRef.current;
        if (!node) return;

        const measure = () => {
            const rect = node.getBoundingClientRect();
            setDockHeight(Math.ceil(rect.height + 8));
        };

        measure();
        const observer = new ResizeObserver(measure);
        observer.observe(node);
        window.addEventListener("resize", measure);
        return () => {
            observer.disconnect();
            window.removeEventListener("resize", measure);
        };
    }, []);

    const scrollChatToBottom = useCallback((behavior: ScrollBehavior) => {
        const el = chatScrollRef.current;
        if (!el) return;
        // Already there: scrollTo would emit no scroll event, so the flag set below
        // would swallow the user's next scroll until the timer cleared it.
        if (distanceFromBottom(el) <= 1) return;
        programmaticScrollRef.current = true;
        if (programmaticScrollTimerRef.current !== null) {
            window.clearTimeout(programmaticScrollTimerRef.current);
        }
        // Safety net in case the animation is interrupted before reaching the bottom
        // (the user wheeling up cancels it): re-read the real position so
        // stickToBottom reflects where the reader actually is.
        programmaticScrollTimerRef.current = window.setTimeout(() => {
            programmaticScrollRef.current = false;
            programmaticScrollTimerRef.current = null;
            const node = chatScrollRef.current;
            if (node) setStickToBottom(distanceFromBottom(node) <= STICK_THRESHOLD_PX);
        }, 800);
        // scrollTo(scrollHeight) lands on the real bottom (the list's paddingBottom
        // included); scrolling a marker element into view would stop dockHeight px short.
        el.scrollTo({ top: el.scrollHeight, behavior });
    }, []);

    useEffect(
        () => () => {
            if (programmaticScrollTimerRef.current !== null) {
                window.clearTimeout(programmaticScrollTimerRef.current);
            }
        },
        []
    );

    const onChatScroll = useCallback(() => {
        const el = chatScrollRef.current;
        if (!el) return;
        const atBottom = distanceFromBottom(el) <= STICK_THRESHOLD_PX;
        if (programmaticScrollRef.current) {
            // Ignore positions passed through by our own scroll; it is over once the
            // bottom is reached.
            if (atBottom) programmaticScrollRef.current = false;
            return;
        }
        setStickToBottom(atBottom);
    }, []);

    // New chat entries: follow them while the user is at the bottom.
    useEffect(() => {
        if (!stickToBottom) return;
        scrollChatToBottom("smooth");
    }, [chat.length, imageSrc, dockHeight, stickToBottom, scrollChatToBottom]);

    // Entries grow after they mount (generated images load asynchronously), which
    // would leave the newest one partly below the fold; re-pin on any size change.
    useEffect(() => {
        const list = chatListRef.current;
        if (!list) return;
        const observer = new ResizeObserver(() => {
            if (stickToBottom) scrollChatToBottom("auto");
        });
        observer.observe(list);
        return () => observer.disconnect();
    }, [stickToBottom, scrollChatToBottom]);

    useEffect(() => {
        if (!imageSrc) return;
        setChat((prev) => [
            ...prev,
            { id: safeUUID(), role: "tool", imageUrl: imageSrc, ts: Date.now() },
        ]);
    }, [imageSrc]);

    const onPromptKeyDown = useCallback(
        (event: KeyboardEvent<HTMLTextAreaElement>) => {
            if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault();
                submitPrompt();
            }
        },
        [submitPrompt]
    );

    const tagButtonBaseClasses =
        "rounded-full border px-3 py-1.5 text-sm transition focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-white/70";
    const selectedPlaceholder = selected?.common ?? "whale";

    return (
        <ProtectedRoute>
            <main
                aria-labelledby="tool-title"
                aria-describedby="tool-instructions"
                aria-busy={isGenerating}
                className="min-h-screen w-full bg-slate-950/90 text-white"
            >
                <NavLinkBar />

                <p id="tool-instructions" className="sr-only">
                    Describe a whale context, optionally add tags or choose a species, then submit
                    to generate.
                </p>

                <div
                    className="relative z-0 w-full pt-20"
                    style={{ height: `calc(100vh - ${NAV_HEIGHT_PX}px)` }}
                >
                    <div
                        ref={chatScrollRef}
                        onScroll={onChatScroll}
                        className="absolute inset-0 overflow-y-auto overscroll-contain px-4 pt-6"
                        style={{ paddingBottom: dockHeight }}
                    >
                        <div
                            ref={chatListRef}
                            className="mx-auto flex w-full max-w-3xl flex-col gap-4"
                        >
                            <div id="tool-title" className="sr-only">
                                Whale Image Generation
                            </div>

                            {chat.length === 0 && (
                                <div className="flex flex-col items-center justify-center gap-3 py-16 text-center text-white/50">
                                    <svg
                                        viewBox="0 0 24 24"
                                        width="40"
                                        height="40"
                                        fill="none"
                                        className="text-cyan-400/40"
                                    >
                                        <path
                                            d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"
                                            stroke="currentColor"
                                            strokeWidth="1.5"
                                            strokeLinecap="round"
                                            strokeLinejoin="round"
                                        />
                                    </svg>
                                    <p className="text-base">
                                        Describe a whale scene below, then press{" "}
                                        <kbd className="rounded bg-white/10 px-1.5 py-0.5 text-xs text-white/70">
                                            Enter
                                        </kbd>{" "}
                                        to generate
                                    </p>
                                    <p className="text-sm text-white/35">
                                        Use preset tags or select a species to refine your prompt
                                    </p>
                                </div>
                            )}

                            {chat.map((msg) => (
                                <div
                                    key={msg.id}
                                    className={`flex flex-col gap-1 ${msg.role === "user" ? "items-end" : "items-start"}`}
                                >
                                    <div
                                        className={
                                            msg.role === "user"
                                                ? "max-w-[85%] rounded-2xl rounded-tr-sm bg-gradient-to-br from-cyan-400/30 to-cyan-500/20 px-5 py-3 text-white shadow-lg border border-cyan-400/30 transition-shadow duration-200 hover:shadow-xl"
                                                : "max-w-[85%] rounded-2xl rounded-tl-sm bg-gradient-to-br from-white/15 to-white/5 px-5 py-3 text-white shadow-lg border border-white/10 transition-shadow duration-200 hover:shadow-xl"
                                        }
                                    >
                                        {msg.text && (
                                            <p className="whitespace-pre-wrap leading-relaxed text-base">
                                                {msg.text}
                                            </p>
                                        )}
                                        {msg.imageUrl && (
                                            <div className="mt-3 overflow-hidden rounded-xl border border-white/20 bg-black/20 shadow-xl">
                                                <Image
                                                    src={msg.imageUrl}
                                                    alt="generated whale image"
                                                    width={1280}
                                                    height={720}
                                                    sizes="(max-width: 768px) 100vw, 640px"
                                                    className="h-auto w-full"
                                                />
                                            </div>
                                        )}
                                    </div>
                                    <span className="px-2 text-xs text-white/40">
                                        {new Date(msg.ts).toLocaleTimeString([], {
                                            hour: "2-digit",
                                            minute: "2-digit",
                                        })}
                                    </span>
                                </div>
                            ))}

                            {isGenerating && (
                                <div className="mr-auto max-w-[85%] rounded-2xl bg-white/5 px-4 py-3">
                                    <NotebookLoader />
                                </div>
                            )}

                            {error && (
                                <div className="rounded-xl border border-red-400/30 bg-red-400/10 px-4 py-3 text-sm text-red-300 shadow-md">
                                    <span className="font-medium">Error:</span> {error}
                                </div>
                            )}
                        </div>
                    </div>

                    <div className="pointer-events-none fixed inset-x-0 bottom-0 z-50 flex items-end justify-center pb-6">
                        <div
                            ref={dockRef}
                            className="pointer-events-auto w-full max-w-3xl px-4 md:px-8 dock-shadow"
                        >
                            <div className="relative rounded-2xl border border-white/15 bg-slate-900/70 p-3 shadow-xl backdrop-blur">
                                <textarea
                                    ref={promptRef}
                                    value={prompt}
                                    onChange={(event) => {
                                        setPrompt(event.target.value);
                                        autoSize();
                                    }}
                                    onInput={autoSize}
                                    onKeyDown={onPromptKeyDown}
                                    placeholder={`Describe a ${selectedPlaceholder}!`}
                                    className="max-h-60 w-full resize-none rounded-xl bg-transparent p-3 pr-16 text-white placeholder:text-white/40 outline-none focus:ring-1 focus:ring-cyan-400/50 transition-shadow"
                                    rows={1}
                                />

                                <div className="mt-2 flex items-center justify-center gap-3">
                                    <button
                                        type="button"
                                        onClick={() =>
                                            setActiveTab((value) =>
                                                value === "tags" ? null : "tags"
                                            )
                                        }
                                        className={`flex-1 rounded-xl border border-white/15 bg-white/10 px-4 py-2 text-center text-sm text-white transition-all duration-200 hover:bg-white/20 hover:border-white/30 hover:shadow-md ${
                                            activeTab === "tags"
                                                ? "bg-white/20 border-white/30"
                                                : ""
                                        }`}
                                    >
                                        Preset Tags
                                    </button>
                                    <button
                                        type="button"
                                        onClick={() =>
                                            setActiveTab((value) =>
                                                value === "species" ? null : "species"
                                            )
                                        }
                                        className={`flex-1 rounded-xl border border-white/15 bg-white/10 px-4 py-2 text-center text-sm text-white transition-all duration-200 hover:bg-white/20 hover:border-white/30 hover:shadow-md ${
                                            activeTab === "species"
                                                ? "bg-white/20 border-white/30"
                                                : ""
                                        }`}
                                    >
                                        Choose Species
                                    </button>
                                    <ModelSelector
                                        selectedModelId={selectedModelId}
                                        onSelect={setSelectedModelId}
                                        isOpen={activeTab === "model"}
                                        onToggle={() =>
                                            setActiveTab((v) => (v === "model" ? null : "model"))
                                        }
                                    />
                                </div>

                                <button
                                    type="button"
                                    onClick={submitPrompt}
                                    disabled={isGenerating || !composedPrompt.trim()}
                                    aria-label="Submit prompt"
                                    className="absolute right-4 top-4 rounded-full bg-cyan-300/90 p-2 text-slate-900 transition-all duration-200 hover:bg-cyan-200 hover:scale-110 hover:shadow-lg hover:shadow-cyan-300/30 active:translate-y-px disabled:cursor-not-allowed disabled:bg-white/30 disabled:hover:scale-100 disabled:hover:shadow-none"
                                >
                                    <svg viewBox="0 0 24 24" width="18" height="18" fill="none">
                                        <path
                                            d="M5 12h14M13 5l7 7-7 7"
                                            stroke="currentColor"
                                            strokeWidth="2"
                                            strokeLinecap="round"
                                            strokeLinejoin="round"
                                        />
                                    </svg>
                                </button>
                            </div>
                        </div>
                    </div>

                    {activeTab === "tags" && (
                        <div
                            id="tags-popover"
                            className="popover-surface fixed left-6 bottom-40 z-50 max-h-[60vh] w-80 overflow-y-auto rounded-2xl border border-white/15 p-4 text-white"
                        >
                            {Object.entries(TAG_GROUPS).map(([group, list]) => (
                                <div key={group} className="mb-3">
                                    <div className="mb-2 text-xs uppercase tracking-wider text-white/60">
                                        {group}
                                    </div>
                                    <div className="flex flex-wrap gap-2">
                                        {list.map((tag) => {
                                            const isActive = tags.includes(tag);
                                            const tagClasses = isActive
                                                ? `${tagButtonBaseClasses} border-cyan-300/60 bg-cyan-400/20 text-white`
                                                : `${tagButtonBaseClasses} border-white/15 bg-white/10 text-white/85 hover:bg-white/15`;
                                            return (
                                                <button
                                                    key={tag}
                                                    type="button"
                                                    onClick={() => toggleTag(tag)}
                                                    className={tagClasses}
                                                    aria-pressed={isActive}
                                                    aria-label={`Toggle tag ${tag}`}
                                                >
                                                    {tag}
                                                </button>
                                            );
                                        })}
                                    </div>
                                </div>
                            ))}
                        </div>
                    )}

                    {activeTab === "species" && (
                        <div
                            id="species-popover"
                            className="popover-surface fixed right-6 bottom-40 z-50 grid max-h-[70vh] w-[28rem] gap-4 overflow-y-auto rounded-2xl border border-white/15 p-4 text-white md:grid-cols-2"
                        >
                            <div>
                                <div className="mb-2 text-xs uppercase tracking-wider text-white/60">
                                    Toothed Whales
                                </div>
                                <SpeciesList
                                    species={toothedSpecies}
                                    selectedId={selectedId ?? undefined}
                                    onSelect={(id) => {
                                        setSelectedId(id);
                                        setActiveTab(null);
                                    }}
                                    className="max-h-72 overflow-y-auto pr-1"
                                />
                            </div>
                            <div>
                                <div className="mb-2 text-xs uppercase tracking-wider text-white/60">
                                    Baleen Whales
                                </div>
                                <SpeciesList
                                    species={baleenSpecies}
                                    selectedId={selectedId ?? undefined}
                                    onSelect={(id) => {
                                        setSelectedId(id);
                                        setActiveTab(null);
                                    }}
                                    className="max-h-72 overflow-y-auto pr-1"
                                />
                            </div>
                        </div>
                    )}
                </div>
            </main>
        </ProtectedRoute>
    );
}
