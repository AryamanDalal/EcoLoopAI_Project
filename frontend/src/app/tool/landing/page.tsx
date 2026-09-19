"use client";

// Tool hub shown after login: three cards linking to the generate, upload and
// rating tools over a looping hero video. The layout is composed with absolute
// positioning tuned for desktop viewports.

import { ProtectedRoute } from "@/components/ProtectedRoute";
import { NavLinkBar } from "@/components/organisms/NavLinkBar";
import { motion, type Variants } from "framer-motion";
import Image from "next/image";
import Link from "next/link";

const FadeVariant: Variants = {
    offscreen: { opacity: 0, transition: { duration: 0.5, ease: "easeOut" } },
    onscreen: { opacity: 1, transition: { duration: 0.5, ease: "easeOut" } },
};

type ToolCardProps = {
    href: string;
    src: string;
    label: "Generate" | "Upload" | "Rate";
    popup: string;
    className?: string;
};

function ToolCard({ href, src, label, popup, className = "" }: ToolCardProps) {
    return (
        <Link href={href} className="group block" aria-label={`${label} — ${popup}`}>
            <motion.div
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.45, ease: "easeOut" }}
                whileHover={{ scale: 1.01, y: -2, transition: { duration: 0.2 } }}
                className={`relative overflow-hidden rounded-3xl shadow-xl h-full ${className}`}
            >
                <Image
                    src={src}
                    alt=""
                    fill
                    sizes="(min-width: 768px) 56rem, 100vw"
                    className="object-cover"
                />
                <div className="absolute inset-0 group-hover:bg-black/40" />
                <div className="absolute inset-x-0 bottom-0">
                    <div className="bg-gradient-to-t from-black/70 px-6 pb-6 pt-12">
                        <p className="text-2xl font-extrabold text-white">{label}</p>
                    </div>
                </div>
                <div className="absolute inset-x-0 bottom-24 px-6">
                    <p className="translate-y-2 opacity-0 text-white transition-all group-hover:translate-y-0 group-hover:opacity-100">
                        {popup}
                    </p>
                </div>
            </motion.div>
        </Link>
    );
}

export default function ToolLanding() {
    return (
        <ProtectedRoute>
            <main className="relative min-h-screen">
                <header className="fixed inset-x-0 top-0 z-40">
                    <NavLinkBar />
                </header>

                <section className="relative" style={{ minHeight: "max(100vh, 52rem)" }}>
                    <div
                        className="absolute inset-0 z-0"
                        aria-hidden="true"
                        style={{
                            backgroundImage: "url(/hero/hero3.JPG)",
                            backgroundSize: "cover",
                        }}
                    />

                    <video
                        className="absolute inset-0 object-cover"
                        playsInline
                        autoPlay
                        loop
                        muted
                        aria-hidden="true"
                        tabIndex={-1}
                        style={{ width: "100%", height: "100%" }}
                    >
                        <source src="/tool-hero/landing.webm" type="video/webm" />
                        <source src="/tool-hero/landing.mp4" type="video/mp4" />
                    </video>

                    <div
                        className="absolute top-0 left-0"
                        style={{
                            zIndex: 10,
                            height: "100%",
                            width: "46vw",
                            background:
                                "linear-gradient(90deg, rgba(var(--color-secondary-rgb),0.85), rgba(var(--color-secondary-rgb),0.45), transparent)",
                        }}
                    />

                    <div className="absolute z-30 top-60 left-10">
                        <motion.div
                            variants={FadeVariant}
                            initial="offscreen"
                            animate="onscreen"
                            className="splash-text !text-transparent bg-clip-text bg-gradient-to-r from-[var(--color-primary)] to-[var(--color-accent)]"
                        >
                            Dive In.
                        </motion.div>
                    </div>

                    <div className="absolute z-30 right-16 top-20 grid w-[120vw] max-w-4xl grid-cols-1 gap-8">
                        <ToolCard
                            href="/tool"
                            src="/tool-hero/generate.JPEG"
                            label="Generate"
                            popup="Generate realistic images with our tool!"
                            className="min-h-[18rem] md:min-h-[22rem] w-full"
                        />

                        <div className="grid grid-cols-2 gap-8">
                            <ToolCard
                                href="/tool/upload"
                                src="/tool-hero/upload.JPEG"
                                label="Upload"
                                popup="Upload and tag your own images!"
                                className="min-h-[12rem] md:min-h-[14rem] w-full"
                            />

                            <ToolCard
                                href="/tool/rating"
                                src="/tool-hero/rate.JPEG"
                                label="Rate"
                                popup="Help us evaluate generated images and improve the model!"
                                className="min-h-[12rem] md:min-h-[14rem] w-full"
                            />
                        </div>
                    </div>
                </section>
            </main>
        </ProtectedRoute>
    );
}
