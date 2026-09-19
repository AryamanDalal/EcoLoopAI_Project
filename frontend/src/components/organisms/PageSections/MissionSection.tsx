"use client";

// Home-page mission statement over a slow full-screen image carousel. Rendered
// inside the page's <main>, so the root is a <section> rather than a second main
// landmark.

import Image from "next/image";
import { motion, type Variants } from "framer-motion";
import { useEffect, useState } from "react";

const IMAGES = [
    { src: "/hero/hero1.JPG", alt: "Wherever, whenever." },
    {
        src: "/hero/hero2.JPG",
        alt: "Aerial drone view of a whale surfacing in open ocean water.",
    },
    {
        src: "/hero/hero3.JPG",
        alt: "Whale tail fluke breaking the ocean surface at sunset.",
    },
];

const INTERVAL = 10_000;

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

export default function MissionSection() {
    const [slide, setSlide] = useState(0);
    useEffect(() => {
        const t = setInterval(() => setSlide((i) => (i + 1) % IMAGES.length), INTERVAL);
        return () => clearInterval(t);
    }, []);

    return (
        <section
            id="mission"
            aria-labelledby="mission-title mission-description"
            className="relative w-full bg-[var(--color-secondary)] text-[var(--color-text)]"
        >
            <div className="relative">
                <section
                    id="mission-splash"
                    role="region"
                    aria-label="mission statement and lab info"
                    aria-labelledby="mission-title"
                    aria-describedby="mission-description mission-description2"
                    className="relative h-[100dvh] overflow-hidden"
                >
                    <div
                        className="absolute inset-0 z-0"
                        role="group"
                        aria-roledescription="carousel"
                        aria-label="background imagery of whales"
                        aria-live="polite"
                        aria-atomic="true"
                    >
                        {IMAGES.map((x, i) => (
                            <Image
                                key={x.src}
                                src={x.src}
                                width={1920}
                                height={1080}
                                alt={x.alt}
                                aria-hidden={i !== slide}
                                className={`slider ${i === slide ? "current-active" : ""}`}
                                priority={i === slide}
                            />
                        ))}
                    </div>

                    <div className="absolute inset-0 z-10 bg-black/50" aria-hidden="true" />

                    <div
                        className="relative z-20 flex h-full items-start justify-center px-8 pt-24 md:px-16"
                        role="group"
                        aria-labelledby="mission-title mission-description"
                    >
                        <section className="text-center">
                            <motion.div
                                initial="offscreen"
                                whileInView="onscreen"
                                viewport={{ amount: 0.65, once: false }}
                                variants={FadeVariant}
                            >
                                <h1
                                    id="mission-title"
                                    className="splash-text !text-[var(--color-secondary)]"
                                >
                                    🐋 Love whales? Us too.
                                </h1>
                            </motion.div>

                            <motion.div
                                initial="offscreen"
                                whileInView="onscreen"
                                viewport={{ amount: 0.65, once: false }}
                                variants={FadeVariant}
                            >
                                <h2
                                    id="mission-description"
                                    className="w-full max-w-screen-lg mx-auto accent-text !text-white px-8 pt-50 md:px-16"
                                >
                                    The Marine Robotics and Remote Sensing Laboratory (MaRRS) of the
                                    Duke Marine Lab works as a center to promote interdisciplinary
                                    research using unoccupied aircraft systems (UAS, aka drones) and
                                    other small robotic platforms in service of conservation,
                                    research, and monitoring efforts of marine flora and fauna.
                                </h2>
                            </motion.div>

                            <motion.div
                                initial="offscreen"
                                whileInView="onscreen"
                                viewport={{ amount: 0.65, once: false }}
                                variants={FadeVariant}
                            >
                                <h2
                                    id="mission-description2"
                                    className="w-full max-w-screen-lg mx-auto accent-text !text-white"
                                >
                                    With ecoLoop, we aim to provide extremely detailed, lifelike,
                                    and context-aware and posable photos of whales and other marine
                                    species that might be hard to document in the wild. With a wider
                                    dataset of species in many contexts, we hope to aid remote
                                    sensing efforts.
                                </h2>
                            </motion.div>
                        </section>
                    </div>
                </section>
            </div>
        </section>
    );
}
