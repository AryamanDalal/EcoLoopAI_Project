"use client";

// Profile page: view and edit the signed-in user's display name, username,
// organization and bio. A 401 from either request means the token expired
// between page load and the call, so the session is cleared and the user is
// sent back to /login with a redirect to return here.

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { NavLinkBar } from "@/components/organisms/NavLinkBar";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { ApiError, apiService } from "@/lib/api";
import { useAuthSession } from "@/components/providers/AuthSessionProvider";
import type { UserProfile } from "@/types/user";

function formatErrorMessage(error: unknown, fallback: string): string {
    if (error instanceof ApiError) {
        return error.requestId
            ? `${error.message} (request ID: ${error.requestId})`
            : error.message;
    }
    return error instanceof Error ? error.message : fallback;
}

function formatDate(iso: string): string {
    // new Date(...) never throws; an unparsable value yields NaN, so check for it
    // explicitly and fall back to the raw string instead of rendering "Invalid Date".
    const date = new Date(iso);
    return Number.isNaN(date.getTime())
        ? iso
        : date.toLocaleDateString("en-US", { year: "numeric", month: "long", day: "numeric" });
}

function ProfileContent() {
    const router = useRouter();
    const { session, signOut } = useAuthSession();
    const [profile, setProfile] = useState<UserProfile | null>(null);
    const [loading, setLoading] = useState(true);
    const [editing, setEditing] = useState(false);
    const [saving, setSaving] = useState(false);
    const [message, setMessage] = useState<string | null>(null);
    const [isError, setIsError] = useState(false);
    const [formData, setFormData] = useState({
        display_name: "",
        username: "",
        organization: "",
        bio: "",
    });

    const redirectToLogin = useCallback(() => {
        signOut();
        router.push("/login?redirect=%2Fprofile");
    }, [router, signOut]);

    const loadProfile = useCallback(async () => {
        setLoading(true);
        setMessage(null);

        try {
            setProfile(await apiService.getProfile());
            setIsError(false);
        } catch (err) {
            if (err instanceof ApiError && err.status === 401) {
                redirectToLogin();
                return;
            }
            setProfile(null);
            setIsError(true);
            setMessage(formatErrorMessage(err, "Failed to load profile."));
        } finally {
            setLoading(false);
        }
    }, [redirectToLogin]);

    useEffect(() => {
        void loadProfile();
    }, [loadProfile]);

    const startEditing = () => {
        if (!profile) return;
        setFormData({
            display_name: profile.display_name || "",
            username: profile.username || "",
            organization: profile.organization || "",
            bio: profile.bio || "",
        });
        setMessage(null);
        setEditing(true);
    };

    const cancelEditing = () => {
        setEditing(false);
        setIsError(false);
        setMessage(null);
    };

    const handleSave = async () => {
        if (!formData.display_name.trim()) {
            setIsError(true);
            setMessage("Display name is required.");
            return;
        }

        setSaving(true);
        setMessage(null);

        try {
            const updated = await apiService.updateProfile({
                display_name: formData.display_name.trim(),
                username: formData.username.trim() || null,
                organization: formData.organization.trim() || null,
                bio: formData.bio.trim() || null,
            });
            if (!updated) {
                throw new Error("Update failed.");
            }
            setProfile(updated);
            setEditing(false);
            setIsError(false);
            setMessage("Profile updated successfully.");
        } catch (err) {
            if (err instanceof ApiError && err.status === 401) {
                redirectToLogin();
                return;
            }
            setIsError(true);
            setMessage(formatErrorMessage(err, "Failed to update profile."));
        } finally {
            setSaving(false);
        }
    };

    const handleLogout = () => {
        signOut();
        router.push("/login");
    };

    return (
        <main className="relative min-h-screen bg-slate-950 text-white">
            <div className="absolute inset-0 -z-10 bg-[radial-gradient(circle_at_top,_rgba(13,148,196,0.35),_transparent_65%)]" />
            <div className="pointer-events-none absolute inset-0 -z-10 bg-gradient-to-b from-slate-900/30 via-slate-950/40 to-slate-950" />

            <NavLinkBar />
            <div className="flex items-center justify-center px-6 py-24">
                <div className="w-full max-w-lg space-y-6 rounded-3xl border border-white/15 bg-white/10 p-8 shadow-xl backdrop-blur">
                    {loading && (
                        <p className="text-center text-sm text-white/70 animate-pulse">
                            Loading profile&hellip;
                        </p>
                    )}

                    {!loading && !profile && message && (
                        <div className="space-y-4 text-center">
                            <p className="text-sm text-red-300">{message}</p>
                            {session && (
                                <div className="rounded-2xl border border-white/10 bg-slate-950/30 p-4 text-left text-sm">
                                    <p className="text-white/50">Session email</p>
                                    <p>{session.email}</p>
                                    <p className="mt-3 text-white/50">Role</p>
                                    <p>{session.role}</p>
                                </div>
                            )}
                            <button
                                type="button"
                                onClick={() => void loadProfile()}
                                className="rounded-2xl border border-white/20 px-5 py-2 text-sm font-semibold text-white transition hover:border-cyan-200 hover:bg-white/10"
                            >
                                Retry profile load
                            </button>
                        </div>
                    )}

                    {profile && !editing && (
                        <>
                            <div>
                                <h1 className="text-3xl font-semibold">
                                    {profile.display_name || "EcoLoop user"}
                                </h1>
                                <div className="mt-2 flex flex-wrap items-center gap-2">
                                    <span className="rounded-full bg-cyan-300/20 px-3 py-0.5 text-xs font-medium text-cyan-200">
                                        {profile.role}
                                    </span>
                                    {profile.email_status === "verified" && (
                                        <span className="rounded-full bg-emerald-300/20 px-3 py-0.5 text-xs font-medium text-emerald-200">
                                            verified
                                        </span>
                                    )}
                                </div>
                            </div>

                            <div className="space-y-4 text-sm">
                                <div>
                                    <span className="text-white/50">Email</span>
                                    <p>{profile.email}</p>
                                </div>
                                {profile.username && (
                                    <div>
                                        <span className="text-white/50">Username</span>
                                        <p>{profile.username}</p>
                                    </div>
                                )}
                                {profile.organization && (
                                    <div>
                                        <span className="text-white/50">Organization</span>
                                        <p>{profile.organization}</p>
                                    </div>
                                )}
                                {profile.bio && (
                                    <div>
                                        <span className="text-white/50">Bio</span>
                                        <p className="whitespace-pre-wrap">{profile.bio}</p>
                                    </div>
                                )}
                                <div>
                                    <span className="text-white/50">Member since</span>
                                    <p>{formatDate(profile.created_at)}</p>
                                </div>
                                {profile.admin_approval !== "approved" && (
                                    <div>
                                        <span className="text-white/50">Account status</span>
                                        <p className="text-amber-200">{profile.admin_approval}</p>
                                    </div>
                                )}
                            </div>

                            {message && (
                                <p
                                    className={`text-sm ${isError ? "text-red-300" : "text-emerald-200"}`}
                                >
                                    {message}
                                </p>
                            )}

                            <div className="flex gap-3">
                                <button
                                    onClick={startEditing}
                                    className="flex-1 rounded-2xl bg-cyan-300 px-6 py-3 text-base font-semibold text-slate-900 transition hover:bg-cyan-200"
                                >
                                    Edit Profile
                                </button>
                                <button
                                    onClick={handleLogout}
                                    className="flex-1 rounded-2xl border border-white/20 bg-transparent px-6 py-3 text-base font-semibold text-white transition hover:border-cyan-200 hover:bg-white/10"
                                >
                                    Logout
                                </button>
                            </div>
                        </>
                    )}

                    {profile && editing && (
                        <>
                            <div>
                                <h1 className="text-3xl font-semibold">Edit Profile</h1>
                                <p className="mt-2 text-sm text-white/70">
                                    Update your personal information.
                                </p>
                            </div>

                            <label className="block space-y-2 text-sm">
                                <span>Display name</span>
                                <input
                                    type="text"
                                    required
                                    value={formData.display_name}
                                    onChange={(e) =>
                                        setFormData({ ...formData, display_name: e.target.value })
                                    }
                                    className="w-full rounded-xl border border-white/20 bg-slate-950/40 px-4 py-3 outline-none focus:border-cyan-200 focus:ring-1 focus:ring-cyan-400/50 transition-shadow"
                                />
                            </label>

                            <label className="block space-y-2 text-sm">
                                <span>Username</span>
                                <input
                                    type="text"
                                    value={formData.username}
                                    onChange={(e) =>
                                        setFormData({ ...formData, username: e.target.value })
                                    }
                                    placeholder="Optional"
                                    className="w-full rounded-xl border border-white/20 bg-slate-950/40 px-4 py-3 outline-none focus:border-cyan-200 focus:ring-1 focus:ring-cyan-400/50 transition-shadow"
                                />
                            </label>

                            <label className="block space-y-2 text-sm">
                                <span>Organization</span>
                                <input
                                    type="text"
                                    value={formData.organization}
                                    onChange={(e) =>
                                        setFormData({ ...formData, organization: e.target.value })
                                    }
                                    placeholder="Optional"
                                    className="w-full rounded-xl border border-white/20 bg-slate-950/40 px-4 py-3 outline-none focus:border-cyan-200 focus:ring-1 focus:ring-cyan-400/50 transition-shadow"
                                />
                            </label>

                            <label className="block space-y-2 text-sm">
                                <span>Bio</span>
                                <textarea
                                    value={formData.bio}
                                    onChange={(e) =>
                                        setFormData({ ...formData, bio: e.target.value })
                                    }
                                    placeholder="Tell us about yourself"
                                    maxLength={500}
                                    rows={4}
                                    className="w-full resize-none rounded-xl border border-white/20 bg-slate-950/40 px-4 py-3 outline-none focus:border-cyan-200 focus:ring-1 focus:ring-cyan-400/50 transition-shadow"
                                />
                                <span className="text-xs text-white/40">
                                    {formData.bio.length}/500
                                </span>
                            </label>

                            <div className="space-y-3 rounded-xl border border-white/10 bg-slate-950/30 p-4 text-sm">
                                <div>
                                    <span className="text-white/50">Email</span>
                                    <p>{profile.email}</p>
                                </div>
                                <div>
                                    <span className="text-white/50">Role</span>
                                    <p>{profile.role}</p>
                                </div>
                            </div>

                            {message && (
                                <p
                                    className={`text-sm ${isError ? "text-red-300" : "text-emerald-200"}`}
                                >
                                    {message}
                                </p>
                            )}

                            <div className="flex gap-3">
                                <button
                                    onClick={handleSave}
                                    disabled={saving}
                                    className="flex-1 rounded-2xl bg-cyan-300 px-6 py-3 text-base font-semibold text-slate-900 transition hover:bg-cyan-200 disabled:cursor-not-allowed disabled:bg-white/30"
                                >
                                    {saving ? "Saving\u2026" : "Save changes"}
                                </button>
                                <button
                                    onClick={cancelEditing}
                                    disabled={saving}
                                    className="flex-1 rounded-2xl border border-white/20 bg-transparent px-6 py-3 text-base font-semibold text-white transition hover:border-cyan-200 hover:bg-white/10 disabled:cursor-not-allowed disabled:opacity-50"
                                >
                                    Cancel
                                </button>
                            </div>
                        </>
                    )}
                </div>
            </div>
        </main>
    );
}

export default function ProfilePage() {
    return (
        <ProtectedRoute>
            <ProfileContent />
        </ProtectedRoute>
    );
}
