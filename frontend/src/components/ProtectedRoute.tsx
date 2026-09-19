"use client";

// Client-side auth gate. Waits for AuthSessionProvider to settle, then redirects
// unauthenticated visitors to /login with the current URL in ?redirect= so they
// land back here after signing in.

import { useEffect } from "react";
import { useAuthSession } from "@/components/providers/AuthSessionProvider";

interface ProtectedRouteProps {
    children: React.ReactNode;
    fallback?: React.ReactNode;
}

export function ProtectedRoute({ children, fallback }: ProtectedRouteProps) {
    const { isAuthenticated, isReady, status } = useAuthSession();

    useEffect(() => {
        if (!isReady || status === "authenticated") {
            return;
        }

        const currentPath = encodeURIComponent(
            `${window.location.pathname}${window.location.search}${window.location.hash}`
        );
        window.location.replace(`/login?redirect=${currentPath}`);
    }, [isReady, status]);

    if (!isReady || status === "checking") {
        return (
            fallback || (
                <div className="flex min-h-screen items-center justify-center bg-slate-950">
                    <div className="text-center text-white">
                        <div className="mb-4 text-2xl">Loading...</div>
                    </div>
                </div>
            )
        );
    }

    return isAuthenticated ? <>{children}</> : null;
}
