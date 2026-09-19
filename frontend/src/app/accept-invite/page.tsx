"use client";

// Accept-invite page for admin-invited users. The invite email links here with
// ?token=; the user chooses a password and the backend marks the account as
// verified and approved in one step (POST /users/accept-invite). Modeled on
// verify-email: useSearchParams requires the Suspense wrapper for prerendering.

import { FormEvent, Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { NavLinkBar } from "@/components/organisms/NavLinkBar";
import { apiService } from "@/lib/api";
import Link from "next/link";

// Mirrors the backend's AcceptInviteRequest password constraint.
const MIN_PASSWORD_LENGTH = 8;

function AcceptInviteForm() {
    const searchParams = useSearchParams();
    const token = searchParams.get("token");
    const [password, setPassword] = useState("");
    const [confirmPassword, setConfirmPassword] = useState("");
    const [loading, setLoading] = useState(false);
    const [status, setStatus] = useState<"form" | "success">("form");
    const [message, setMessage] = useState<string | null>(null);
    const [isError, setIsError] = useState(false);

    const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
        event.preventDefault();
        setMessage(null);
        setIsError(false);

        if (!token) {
            setIsError(true);
            setMessage("No invite token found in the URL.");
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
            const data = await apiService.acceptInvite(token, password);
            setStatus("success");
            setMessage(data.message || "Invite accepted. You can now log in.");
        } catch (err) {
            setIsError(true);
            setMessage(err instanceof Error ? err.message : "Could not accept the invite.");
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
                {status === "success" ? (
                    <div className="w-full max-w-md space-y-6 rounded-3xl border border-white/15 bg-white/10 p-8 text-center shadow-xl backdrop-blur">
                        <h1 className="text-3xl font-semibold">Invite accepted</h1>
                        <p className="text-sm text-emerald-200">{message}</p>
                        <Link
                            href="/login"
                            className="inline-block rounded-2xl bg-cyan-300 px-6 py-3 text-base font-semibold text-slate-900 transition hover:bg-cyan-200"
                        >
                            Continue to login
                        </Link>
                    </div>
                ) : (
                    <form
                        onSubmit={handleSubmit}
                        className="w-full max-w-md space-y-6 rounded-3xl border border-white/15 bg-white/10 p-8 shadow-xl backdrop-blur"
                    >
                        <div>
                            <h1 className="text-3xl font-semibold">Set your password</h1>
                            <p className="mt-2 text-sm text-white/70">
                                Choose a password to finish setting up your invited account.
                            </p>
                        </div>

                        {!token && (
                            <p className="text-sm text-red-300">
                                This link is missing its invite token. Open the link from your
                                invitation email again.
                            </p>
                        )}

                        <label className="block space-y-2 text-sm">
                            <span>Password</span>
                            <input
                                type="password"
                                required
                                minLength={MIN_PASSWORD_LENGTH}
                                autoComplete="new-password"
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
                                autoComplete="new-password"
                                value={confirmPassword}
                                onChange={(event) => setConfirmPassword(event.target.value)}
                                className="w-full rounded-xl border border-white/20 bg-slate-950/40 px-4 py-3 outline-none focus:border-cyan-200 focus:ring-1 focus:ring-cyan-400/50 transition-shadow"
                            />
                        </label>

                        {message && (
                            <p
                                className={`text-sm ${isError ? "text-red-300" : "text-emerald-200"}`}
                            >
                                {message}
                            </p>
                        )}

                        <button
                            type="submit"
                            disabled={loading || !token}
                            className="w-full rounded-2xl bg-cyan-300 px-6 py-3 text-base font-semibold text-slate-900 transition-all duration-200 hover:bg-cyan-200 hover:shadow-lg hover:shadow-cyan-300/20 active:translate-y-px disabled:cursor-not-allowed disabled:bg-white/30"
                        >
                            {loading ? "Saving…" : "Accept invite"}
                        </button>

                        <p className="text-center text-sm text-white/60">
                            Already set up?{" "}
                            <Link
                                href="/login"
                                className="text-cyan-200 transition hover:text-cyan-100"
                            >
                                Sign in
                            </Link>
                        </p>
                    </form>
                )}
            </div>
        </main>
    );
}

export default function AcceptInvitePage() {
    return (
        <Suspense fallback={<div className="min-h-screen bg-slate-950" />}>
            <AcceptInviteForm />
        </Suspense>
    );
}
