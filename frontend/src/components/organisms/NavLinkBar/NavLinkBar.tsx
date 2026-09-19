"use client";

// Fixed top navigation. Auth-dependent links (Login/Register vs Profile/Logout) are
// derived from AuthSessionProvider. Outside the /tool pages the bar slides away on
// scroll-down and returns on scroll-up so it does not cover long content.

import { LinkButton, LinkButtonVariant } from "@/components/atoms/LinkButton";
import { useAuthSession } from "@/components/providers/AuthSessionProvider";
import Image from "next/image";
import Link from "next/link";
import { usePathname } from "next/navigation";
import * as React from "react";
import { useScroll, useMotionValueEvent, motion } from "framer-motion";

interface NavLink {
    href: string;
    label: string;
}

const BASE_NAV_LINKS: NavLink[] = [
    { href: "/", label: "Home" },
    { href: "/#helpsection", label: "Guide" },
    { href: "/#missionsection", label: "Mission" },
    { href: "/contact", label: "Contact" },
    { href: "/background-player", label: "Background Player" },
    { href: "/tool/landing", label: "Tool" },
    { href: "/tool/train", label: "Train" },
];

export const NavLinkBar: React.FC = () => {
    const pathname = usePathname();
    const { signOut, status } = useAuthSession();
    const toolPage = pathname?.startsWith("/tool");
    let authLinks: NavLink[] = [];
    if (status === "authenticated") {
        authLinks = [{ href: "/profile", label: "Profile" }];
    } else if (status === "unauthenticated") {
        authLinks = [
            { href: "/login", label: "Login" },
            { href: "/register", label: "Register" },
        ];
    }
    const activeLinks = [...BASE_NAV_LINKS, ...authLinks];

    // Scroll-based hide animation
    const { scrollY } = useScroll();
    const [fadeState, setFadeState] = React.useState<"onscreen" | "offscreen">("onscreen");
    const refY = React.useRef(0);
    useMotionValueEvent(scrollY, "change", (i) => {
        if (toolPage) return;
        const delta = i - refY.current;
        refY.current = i;
        if (delta > 5 && fadeState !== "offscreen") setFadeState("offscreen");
        if (delta < -5 && fadeState !== "onscreen") setFadeState("onscreen");
    });

    return (
        <motion.nav
            className="fixed inset-x-0 top-0 z-[125] bg-gradient-to-b from-slate-950/95 to-transparent backdrop-blur-sm"
            role="navigation"
            aria-label="main navigation bar"
            animate={fadeState}
            variants={{
                onscreen: { opacity: 1, y: 0 },
                offscreen: { opacity: 0, y: -100 },
            }}
            transition={{ duration: 0.3, ease: "easeOut" }}
        >
            <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3 md:px-6">
                <Link href="/" className="flex-shrink-0" aria-label="go to homepage">
                    <Image
                        src="/misc-icons/logo.png"
                        alt="logo for the duke marine robotics & remote sensing lab"
                        width={180}
                        height={90}
                        className="h-12 w-auto md:h-14"
                    />
                </Link>

                <div className="flex items-center gap-2 md:gap-4">
                    {activeLinks.map((link) => (
                        <LinkButton
                            key={link.href}
                            href={link.href}
                            variant={LinkButtonVariant.NAV_BAR}
                            aria-current={pathname === link.href ? "page" : undefined}
                            aria-label={`Go to ${link.label}`}
                        >
                            {link.label}
                        </LinkButton>
                    ))}
                    {status === "authenticated" && (
                        <button
                            type="button"
                            onClick={signOut}
                            className="rounded-full border border-white/15 bg-white/10 px-4 py-2 text-sm font-medium text-white transition hover:border-cyan-200 hover:bg-cyan-300/20"
                        >
                            Logout
                        </button>
                    )}
                </div>
            </div>
        </motion.nav>
    );
};
