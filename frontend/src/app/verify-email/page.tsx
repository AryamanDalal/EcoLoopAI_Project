"use client";

// Email verification landing page. Reads ?token= from the verification link and
// submits it once on mount; the Suspense wrapper is required because
// useSearchParams suspends during static prerendering.

import { useState, useEffect, Suspense } from "react";
import { useSearchParams } from "next/navigation";
import { NavLinkBar } from "@/components/organisms/NavLinkBar";
import { apiService } from "@/lib/api";
import Link from "next/link";

function VerifyEmailContent() {
    const searchParams = useSearchParams();
    const [status, setStatus] = useState<"loading" | "success" | "error">("loading");
    const [message, setMessage] = useState("");

    useEffect(() => {
        const token = searchParams.get("token");

        if (!token) {
            setStatus("error");
            setMessage("No verification token found in the URL.");
            return;
        }

        (async () => {
            try {
                const data = await apiService.verifyEmail(token);
                setStatus("success");
                setMessage(data.message || "Email verified successfully!");
            } catch (err) {
                setStatus("error");
                setMessage(err instanceof Error ? err.message : "Verification failed.");
            }
        })();
    }, [searchParams]);

    return (
        <main className="relative min-h-screen bg-slate-950 text-white">
            <div className="absolute inset-0 -z-10 bg-[radial-gradient(circle_at_top,_rgba(13,148,196,0.35),_transparent_65%)]" />
            <div className="pointer-events-none absolute inset-0 -z-10 bg-gradient-to-b from-slate-900/30 via-slate-950/40 to-slate-950" />

            <NavLinkBar />
            <div className="flex items-center justify-center px-6 py-24">
                <div className="w-full max-w-md space-y-6 rounded-3xl border border-white/15 bg-white/10 p-8 shadow-xl backdrop-blur text-center">
                    <h1 className="text-3xl font-semibold">Email Verification</h1>

                    {status === "loading" && (
                        <p className="text-sm text-white/70 animate-pulse">
                            Verifying your email&hellip;
                        </p>
                    )}

                    {status === "success" && (
                        <>
                            <p className="text-sm text-emerald-200">{message}</p>
                            <Link
                                href="/login"
                                className="inline-block rounded-2xl bg-cyan-300 px-6 py-3 text-base font-semibold text-slate-900 transition hover:bg-cyan-200"
                            >
                                Continue to login
                            </Link>
                        </>
                    )}

                    {status === "error" && (
                        <>
                            <p className="text-sm text-red-300">{message}</p>
                            <Link
                                href="/register"
                                className="inline-block text-sm text-cyan-200 transition hover:text-cyan-100"
                            >
                                Back to registration
                            </Link>
                        </>
                    )}
                </div>
            </div>
        </main>
    );
}

export default function VerifyEmailPage() {
    return (
        <Suspense fallback={<div className="min-h-screen bg-slate-950" />}>
            <VerifyEmailContent />
        </Suspense>
    );
}
