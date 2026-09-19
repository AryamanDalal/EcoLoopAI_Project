"use client";

// Login page. On success the token is stored, the session is re-verified against
// the backend, and the browser performs a *hard* navigation to the redirect
// target (see REDIRECT_DELAY_MS) instead of a client-side route change.

import { FormEvent, Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useAuthSession } from "@/components/providers/AuthSessionProvider";
import { NavLinkBar } from "@/components/organisms/NavLinkBar";
import { apiService } from "@/lib/api";
import { clearAuthToken, getSafeRedirectPath, setAuthToken } from "@/lib/auth";
import Link from "next/link";

// Hard navigation (window.location.replace, not router.push) on purpose: a full
// reload guarantees every client provider and SSE hook re-initialises with the
// new auth token instead of relying on each one to react to a token-changed
// event. The short delay lets the success message paint first.
const REDIRECT_DELAY_MS = 150;

function LoginForm() {
    const [email, setEmail] = useState("");
    const [password, setPassword] = useState("");
    const [loading, setLoading] = useState(false);
    const [message, setMessage] = useState<string | null>(null);
    const [isError, setIsError] = useState(false);
    const { isReady, refreshSession, status } = useAuthSession();
    const searchParams = useSearchParams();
    const redirectPath = getSafeRedirectPath(searchParams.get("redirect"));

    useEffect(() => {
        if (!isReady || status !== "authenticated") {
            return;
        }

        window.location.replace(redirectPath);
    }, [isReady, redirectPath, status]);

    const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
        event.preventDefault();
        setLoading(true);
        setMessage(null);
        setIsError(false);

        try {
            const response = await apiService.login({ email, password });
            setAuthToken(response.access_token);
            const session = await refreshSession();

            if (!session) {
                throw new Error("Session verification failed. Please try again.");
            }

            setMessage("Logged in! Redirecting…");
            window.setTimeout(() => window.location.replace(redirectPath), REDIRECT_DELAY_MS);
        } catch (error) {
            clearAuthToken();
            setIsError(true);
            setMessage(error instanceof Error ? error.message : "Login failed.");
        } finally {
            setLoading(false);
        }
    };

    return (
        <main className="relative min-h-screen bg-slate-950 text-white">
            <div className="absolute inset-0 -z-10 bg-[radial-gradient(circle_at_top,_rgba(13,148,196,0.35),_transparent_65%)]" />
            <div className="pointer-events-none absolute inset-0 -z-10 bg-gradient-to-b from-slate-900/30 via-slate-950/40 to-slate-950" />

            <NavLinkBar />
            <div className="flex items-center justify-center px-6 py-24">
                <form
                    onSubmit={handleSubmit}
                    className="w-full max-w-md space-y-6 rounded-3xl border border-white/15 bg-white/10 p-8 shadow-xl backdrop-blur"
                >
                    <div>
                        <h1 className="text-3xl font-semibold">Welcome back</h1>
                        <p className="mt-2 text-sm text-white/70">
                            Sign in with your account credentials.
                        </p>
                    </div>

                    <label className="block space-y-2 text-sm">
                        <span>Email address</span>
                        <input
                            type="email"
                            required
                            value={email}
                            onChange={(event) => setEmail(event.target.value)}
                            className="w-full rounded-xl border border-white/20 bg-slate-950/40 px-4 py-3 outline-none focus:border-cyan-200 focus:ring-1 focus:ring-cyan-400/50 transition-shadow"
                        />
                    </label>

                    <label className="block space-y-2 text-sm">
                        <span>Password</span>
                        <input
                            type="password"
                            required
                            value={password}
                            onChange={(event) => setPassword(event.target.value)}
                            className="w-full rounded-xl border border-white/20 bg-slate-950/40 px-4 py-3 outline-none focus:border-cyan-200 focus:ring-1 focus:ring-cyan-400/50 transition-shadow"
                        />
                    </label>

                    {message && (
                        <p className={`text-sm ${isError ? "text-red-300" : "text-emerald-200"}`}>
                            {message}
                        </p>
                    )}

                    <button
                        type="submit"
                        disabled={loading || status === "checking"}
                        className="w-full rounded-2xl bg-cyan-300 px-6 py-3 text-base font-semibold text-slate-900 transition-all duration-200 hover:bg-cyan-200 hover:shadow-lg hover:shadow-cyan-300/20 active:translate-y-px disabled:cursor-not-allowed disabled:bg-white/30"
                    >
                        {loading ? "Signing in…" : "Sign in"}
                    </button>

                    <p className="text-center text-sm text-white/60">
                        Need an account?{" "}
                        <Link
                            href="/register"
                            className="text-cyan-200 transition hover:text-cyan-100"
                        >
                            Register
                        </Link>
                    </p>
                </form>
            </div>
        </main>
    );
}

export default function LoginPage() {
    return (
        <Suspense fallback={<div className="min-h-screen bg-slate-950" />}>
            <LoginForm />
        </Suspense>
    );
}
