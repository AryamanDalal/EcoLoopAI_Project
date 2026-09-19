"use client";

// Home-page quick-start guide: four alternating text/image steps that animate in
// as they scroll into view. Rendered inside the page's <main>, so the root is a
// <section> rather than a second main landmark.

import { motion, type Variants } from "framer-motion";
import Image from "next/image";

type Step = { id: number; image: string; title: string; accent: string };

const STEPS: Step[] = [
    {
        id: 0,
        image: "/hero/hero1.JPG",
        title: "Step One",
        accent: "Pick any of the wonderful whale species available in our tool.",
    },
    {
        id: 1,
        image: "/hero/hero2.JPG",
        title: "Step Two",
        accent: "Describe the scene using species-preset tags. We'll take care of the rest.",
    },
    {
        id: 2,
        image: "/hero/hero3.JPG",
        title: "Step Three",
        accent: "Generate, keep what you love, and refine as much as you'd like.",
    },
    {
        id: 3,
        image: "/hero/hero4.JPG",
        title: "Step Four",
        accent: "Share, export, save, copy. Hopefully, those images will help track a few whales!",
    },
];

const BounceFadeVariant: Variants = {
    offscreen: {
        scale: 0.75,
        y: 0,
        opacity: 0,
        transition: {
            duration: 0.25,
            ease: "easeOut",
        },
    },
    onscreen: {
        scale: 1,
        opacity: 1,
        y: 0,
        transition: {
            type: "spring",
            bounce: 0.3,
            duration: 0.6,
        },
    },
};

const FadeVariant: Variants = {
    offscreen: {
        opacity: 0,
        transition: {
            duration: 0.9,
            ease: "easeOut",
        },
    },
    onscreen: {
        opacity: 1,
        transition: {
            duration: 0.9,
            ease: "easeOut",
        },
    },
};

function SideSide({ x, i }: { x: Step; i: number }) {
    const counter = i % 2 === 0;

    return (
        <motion.div
            className="grid grid-cols-1 md:grid-cols-2"
            role="region"
            aria-labelledby={`step-title-${x.id}`}
            aria-describedby={`step-desc-${x.id}`}
            initial="offscreen"
            whileInView="onscreen"
            viewport={{ amount: 0.05, margin: "-10% 0px -10% 0px" }}
            style={{ margin: "120px 0", alignItems: "center", gap: 2 }}
        >
            <motion.div
                variants={BounceFadeVariant}
                style={{
                    gridColumn: counter ? "1" : "2",
                    gridRow: 1,
                    display: "flex",
                    alignItems: "center",
                    justifyContent: counter ? "flex-end" : "flex-start",
                }}
            >
                <div
                    className="relative"
                    style={{ maxWidth: 600, textAlign: counter ? "right" : "left" }}
                >
                    <div className="rounded p-4">
                        <h3
                            id={`step-title-${x.id}`}
                            tabIndex={0}
                            className="splash-text !text-[var(--color-primary)] !text-[50px]"
                            style={{ fontFamily: "var(--font-aileron)" }}
                        >
                            {" "}
                            {x.title}{" "}
                        </h3>
                        <p
                            id={`step-desc-${x.id}`}
                            className="accent-text !text-[var(--color-text)] !text-[25px]"
                        >
                            {" "}
                            {x.accent}{" "}
                        </p>
                    </div>
                </div>
            </motion.div>

            <motion.div
                variants={BounceFadeVariant}
                style={{
                    gridColumn: counter ? "2" : "1",
                    gridRow: 1,
                    display: "flex",
                    alignItems: "center",
                    justifyContent: counter ? "flex-start" : "flex-end",
                }}
            >
                <div
                    className="relative"
                    style={{
                        maxWidth: 600,
                        border: "5px solid var(--color-primary)",
                        overflow: "hidden",
                    }}
                >
                    <div
                        className="relative overflow-hidden rounded"
                        style={{ background: "rgba(var(--color-secondary-rgb),0.35)" }}
                    >
                        <Image
                            src={x.image}
                            width={600}
                            height={400}
                            alt={`${x.title}: ${x.accent}`}
                        />
                    </div>
                </div>
            </motion.div>
        </motion.div>
    );
}

export default function HelpSection() {
    return (
        <section
            id="help"
            aria-labelledby="help-title"
            aria-describedby="help-subtitle"
            className="relative w-full bg-[var(--color-secondary)] text-[var(--color-text)]"
        >
            <div className="relative">
                <section className="text-center" role="region" aria-labelledby="help-title">
                    <motion.div
                        initial="offscreen"
                        whileInView="onscreen"
                        viewport={{ amount: 0.65, once: false }}
                        variants={FadeVariant}
                    >
                        <h1
                            id="help-title"
                            tabIndex={0}
                            className="splash-text !text-[var(--color-primary)]"
                        >
                            New to ecoLoop?
                        </h1>
                    </motion.div>

                    <motion.div
                        initial="offscreen"
                        whileInView="onscreen"
                        viewport={{ amount: 0.65, once: false }}
                        variants={FadeVariant}
                    >
                        <h2 id="help-subtitle" className="accent-text !text-[var(--color-text)]">
                            Lets get you going with a quick-start guide!
                        </h2>
                    </motion.div>

                    <div aria-label="step by step guide">
                        {STEPS.map((x, i) => (
                            <SideSide key={x.id} x={x} i={i} />
                        ))}
                    </div>

                    <div className="divider my-12 md:my-12" aria-hidden="true" />
                </section>
            </div>
        </section>
    );
}
