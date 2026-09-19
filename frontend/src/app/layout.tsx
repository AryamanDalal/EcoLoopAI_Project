// Root layout: registers the site fonts as CSS variables, sets default metadata,
// and wraps every route in the error boundary and auth-session provider.
//
// Fonts: Aileron (local, CC0) is exposed as --font-aileron; Caveat (Google) as
// --font-caveat for the handwritten notebook/slot-machine loaders. next/font
// self-hosts Caveat at build time, so no runtime request goes to Google.

import ConditionalFooter from "@/components/ConditionalFooter";
import { ErrorBoundary } from "@/components/ErrorBoundary";
import { AuthSessionProvider } from "@/components/providers/AuthSessionProvider";
import type { Metadata } from "next";
import { Caveat } from "next/font/google";
import localFont from "next/font/local";
import "./globals.css";

const aileron = localFont({
    src: [
        { path: "./fonts/Aileron-SemiBold.woff2", weight: "600" },
        { path: "./fonts/Aileron-Bold.woff2", weight: "700" },
    ],
    variable: "--font-aileron",
});

const caveat = Caveat({
    subsets: ["latin"],
    weight: ["400", "700"],
    variable: "--font-caveat",
    display: "swap",
});

export const metadata: Metadata = {
    title: {
        default: "ecoLoop",
        template: "ecoLoop | %s",
    },
    description:
        "EcoLoop generates synthetic whale imagery, lets the community rate it, and turns the best results into a labeled dataset for training whale-detection models.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
    return (
        // suppressHydrationWarning only covers <html>'s own attributes; it keeps
        // attributes injected by browser extensions before hydration (dark-mode
        // and translation add-ons are common offenders) from surfacing as errors.
        <html lang="en" suppressHydrationWarning>
            <body className={`${aileron.variable} ${caveat.variable} min-h-screen bg-slate-950`}>
                <ErrorBoundary>
                    <AuthSessionProvider>
                        {children}
                        <ConditionalFooter />
                    </AuthSessionProvider>
                </ErrorBoundary>
            </body>
        </html>
    );
}
