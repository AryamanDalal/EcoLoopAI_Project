"use client";

// Landing page: full-viewport hero video with the wordmark and a single call to
// action, followed by the help and mission sections. The hero copy fades out as
// soon as the user scrolls (useScroll + FadeVariant) so it never overlaps the
// sections below. The CTA routes unauthenticated visitors through /login with a
// redirect back to the tool landing.

import { useAuthSession } from "@/components/providers/AuthSessionProvider";
import { NavLinkBar } from "@/components/organisms/NavLinkBar";
import HelpSection from "@/components/organisms/PageSections/HelpSection";
import MissionSection from "@/components/organisms/PageSections/MissionSection";
import { motion, useMotionValueEvent, useScroll, type Variants } from "framer-motion";
import { useRouter } from "next/navigation";
import * as React from "react";

const FadeVariant: Variants = {
    offscreen: {
        opacity: 0,
        transition: {
            duration: 0.4,
            ease: "easeOut",
        },
    },
    onscreen: {
        opacity: 1,
        transition: {
            duration: 0.4,
            ease: "easeOut",
        },
    },
};

export default function Home() {
    const { scrollYProgress } = useScroll();
    const [fadeState, setFadeState] = React.useState<"onscreen" | "offscreen">("onscreen");
    const { status } = useAuthSession();
    const router = useRouter();

    useMotionValueEvent(scrollYProgress, "change", (i) => {
        setFadeState(i > 0.025 ? "offscreen" : "onscreen");
    });

    const handleGetStarted = () => {
        if (status === "checking") {
            return;
        }

        if (status === "unauthenticated") {
            router.push("/login?redirect=%2Ftool%2Flanding");
        } else {
            router.push("/tool/landing");
        }
    };

    return (
        <main
            id="main"
            tabIndex={-1}
            aria-labelledby="site-title tagline"
            className="relative w-full bg-[var(--color-secondary)]"
        >
            <a
                href="#main"
                className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-[200] focus:rounded focus:bg-white focus:px-3 focus:py-2 focus:text-slate-900"
            >
                Skip to main content
            </a>

            <header className="fixed inset-x-0 top-0 z-40">
                <NavLinkBar />
            </header>

            <section
                id="splash"
                aria-labelledby="site-title tagline"
                className="relative h-[100dvh] overflow-hidden"
            >
                <div
                    className="absolute inset-0 z-0"
                    aria-hidden="true"
                    style={{ backgroundImage: "url(/hero/hero3.JPG)", backgroundSize: "cover" }}
                />

                <video
                    className="absolute inset-0 z-0 h-full w-full object-cover"
                    playsInline
                    autoPlay
                    loop
                    muted
                    aria-hidden="true"
                    tabIndex={-1}
                >
                    <source src="/hero/landing.webm" type="video/webm" />
                    <source src="/hero/landing.mp4" type="video/mp4" />
                </video>

                <motion.div variants={FadeVariant} animate={fadeState}>
                    <div className="absolute inset-x-0 bottom-33 flex items-center justify-end md:pr-17 z-45">
                        <section className="w-full max-w-5xl flex items-center justify-end">
                            <h1
                                id="site-title"
                                className="splash-text !text-transparent bg-clip-text bg-gradient-to-r from-[var(--color-muted)] to-[var(--color-primary)]"
                            >
                                ecoLoop
                            </h1>
                        </section>
                    </div>

                    <div className="absolute inset-x-0 bottom-26 justify-items-end md:pr-33 z-45">
                        <section className="w-full max-w-5xl flex items-center justify-end">
                            <h2 id="tagline" className="accent-text !text-[var(--color-text)]">
                                Whalewatching reimagined.
                            </h2>
                        </section>
                    </div>
                </motion.div>

                <motion.div
                    variants={FadeVariant}
                    animate={fadeState}
                    whileHover={{ scale: 1.025, transition: { duration: 0.3 } }}
                    className="absolute inset-x-0 bottom-5 grid items-center justify-items-end pr-5 md:pr-5 z-50"
                >
                    <button
                        onClick={handleGetStarted}
                        disabled={status === "checking"}
                        className="pointer-events-auto px-40 py-5 inline-flex items-center justify-center rounded-full bg-[var(--color-primary)] text-white text-sm font-semibold shadow-sm transition-all duration-200 hover:brightness-115 hover:shadow-xl hover:shadow-[var(--color-primary)]/30 active:translate-y-px disabled:opacity-50 md:text-base"
                    >
                        Click here to get started!
                    </button>
                </motion.div>

                <div
                    className="cutout absolute inset-x-0 z-30 pointer-events-none"
                    aria-hidden="true"
                />
            </section>

            <section
                id="helpsection"
                aria-label="tool guide and explanation"
                className="bg-[var(--color-secondary)] -mt-px"
            >
                <HelpSection />
            </section>

            <section id="missionsection" aria-label="mission statement">
                <MissionSection />
            </section>
        </main>
    );
}
