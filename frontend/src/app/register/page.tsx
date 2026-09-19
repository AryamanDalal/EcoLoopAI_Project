"use client";

// Registration page. Validates the form client-side (mirroring the backend's
// minimum password length) before calling the register endpoint; a successful
// sign-up shows a message instead of redirecting because the account must be
// verified by email before it can log in.

import { FormEvent, useState } from "react";
import { NavLinkBar } from "@/components/organisms/NavLinkBar";
import { apiService } from "@/lib/api";
import Link from "next/link";

// Mirrors the backend's RegisterRequest password constraint.
const MIN_PASSWORD_LENGTH = 8;

export default function RegisterPage() {
    const [email, setEmail] = useState("");
    const [password, setPassword] = useState("");
    const [confirmPassword, setConfirmPassword] = useState("");
    const [displayName, setDisplayName] = useState("");
    const [loading, setLoading] = useState(false);
    const [message, setMessage] = useState<string | null>(null);
    const [isError, setIsError] = useState(false);

    const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
        event.preventDefault();
        setMessage(null);
        setIsError(false);

        if (!displayName.trim()) {
            setIsError(true);
            setMessage("Display name is required.");
            return;
        }

        if (!/\S+@\S+\.\S+/.test(email)) {
            setIsError(true);
            setMessage("Please enter a valid email address.");
            return;
        }

        if (password.length < MIN_PASSWORD_LENGTH) {
            setIsError(true);
            setMessage(`Password must be at least ${MIN_PASSWORD_LENGTH} characters.`);
            return;
        }

        if (password !== confirmPassword) {
            setIsError(true);
            setMessage("Passwords do not match.");
            return;
        }

        setLoading(true);

        try {
            await apiService.register({
                email,
                password,
                confirm_password: confirmPassword,
                display_name: displayName.trim(),
            });
            setIsError(false);
            setMessage("Account created! Check your email for a verification link.");
        } catch (error) {
            setIsError(true);
            setMessage(error instanceof Error ? error.message : "Registration failed.");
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
                        <h1 className="text-3xl font-semibold">Create your account</h1>
                        <p className="mt-2 text-sm text-white/70">
                            Join EcoLoop to start exploring.
                        </p>
                    </div>

                    <label className="block space-y-2 text-sm">
                        <span>Display name</span>
                        <input
                            type="text"
                            required
                            value={displayName}
                            onChange={(event) => setDisplayName(event.target.value)}
                            className="w-full rounded-xl border border-white/20 bg-slate-950/40 px-4 py-3 outline-none focus:border-cyan-200 focus:ring-1 focus:ring-cyan-400/50 transition-shadow"
                        />
                    </label>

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
                            minLength={MIN_PASSWORD_LENGTH}
                            value={password}
                            onChange={(event) => setPassword(event.target.value)}
                            className="w-full rounded-xl border border-white/20 bg-slate-950/40 px-4 py-3 outline-none focus:border-cyan-200 focus:ring-1 focus:ring-cyan-400/50 transition-shadow"
                        />
                    </label>

                    <label className="block space-y-2 text-sm">
                        <span>Confirm password</span>
                        <input
                            type="password"
                            required
                            minLength={MIN_PASSWORD_LENGTH}
                            value={confirmPassword}
                            onChange={(event) => setConfirmPassword(event.target.value)}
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
                        disabled={loading}
                        className="w-full rounded-2xl bg-cyan-300 px-6 py-3 text-base font-semibold text-slate-900 transition-all duration-200 hover:bg-cyan-200 hover:shadow-lg hover:shadow-cyan-300/20 active:translate-y-px disabled:cursor-not-allowed disabled:bg-white/30"
                    >
                        {loading ? "Creating account\u2026" : "Create account"}
                    </button>

                    <p className="text-center text-sm text-white/60">
                        Already have an account?{" "}
                        <Link
                            href="/login"
                            className="text-cyan-200 transition hover:text-cyan-100"
                        >
                            Sign in
                        </Link>
                    </p>
                </form>
            </div>
        </main>
    );
}
