"use client";

// App-wide auth session context. Reads the stored token, validates it against the
// backend session endpoint and exposes status/session/signOut. It re-validates on
// the AUTH_TOKEN_CHANGED_EVENT and on cross-tab storage events; a request counter
// discards responses from superseded refreshes so a stale reply cannot overwrite a
// newer sign-out.

import { apiService, type SessionResponse } from "@/lib/api";
import { AUTH_TOKEN_CHANGED_EVENT, AUTH_TOKEN_KEY, clearAuthToken, getAuthToken } from "@/lib/auth";
import {
    createContext,
    useCallback,
    useContext,
    useEffect,
    useMemo,
    useRef,
    useState,
} from "react";

type AuthStatus = "checking" | "authenticated" | "unauthenticated";

interface AuthSessionContextValue {
    status: AuthStatus;
    session: SessionResponse | null;
    isAuthenticated: boolean;
    isReady: boolean;
    refreshSession: () => Promise<SessionResponse | null>;
    signOut: () => void;
}

const AuthSessionContext = createContext<AuthSessionContextValue | null>(null);

export function AuthSessionProvider({ children }: { children: React.ReactNode }) {
    const [status, setStatus] = useState<AuthStatus>("checking");
    const [session, setSession] = useState<SessionResponse | null>(null);
    const [isReady, setIsReady] = useState(false);
    const refreshRequestIdRef = useRef(0);

    const refreshSession = useCallback(async (): Promise<SessionResponse | null> => {
        const token = getAuthToken();
        const requestId = ++refreshRequestIdRef.current;

        if (!token) {
            setSession(null);
            setStatus("unauthenticated");
            setIsReady(true);
            return null;
        }

        setStatus("checking");

        try {
            const nextSession = await apiService.getCurrentSession();

            if (requestId !== refreshRequestIdRef.current) {
                return nextSession;
            }

            setSession(nextSession);
            setStatus("authenticated");
            setIsReady(true);
            return nextSession;
        } catch (err) {
            console.error("[auth] Session refresh failed:", err);
            if (requestId !== refreshRequestIdRef.current) {
                return null;
            }

            setSession(null);
            setStatus("unauthenticated");
            setIsReady(true);
            return null;
        }
    }, []);

    const signOut = useCallback(() => {
        refreshRequestIdRef.current += 1;
        setSession(null);
        setStatus("unauthenticated");
        setIsReady(true);
        clearAuthToken();
    }, []);

    useEffect(() => {
        void refreshSession();
    }, [refreshSession]);

    useEffect(() => {
        const handleTokenChange = () => {
            void refreshSession();
        };

        const handleStorage = (event: StorageEvent) => {
            if (event.key === null || event.key === AUTH_TOKEN_KEY) {
                void refreshSession();
            }
        };

        window.addEventListener(AUTH_TOKEN_CHANGED_EVENT, handleTokenChange);
        window.addEventListener("storage", handleStorage);

        return () => {
            window.removeEventListener(AUTH_TOKEN_CHANGED_EVENT, handleTokenChange);
            window.removeEventListener("storage", handleStorage);
        };
    }, [refreshSession]);

    const value = useMemo<AuthSessionContextValue>(
        () => ({
            status,
            session,
            isAuthenticated: status === "authenticated",
            isReady,
            refreshSession,
            signOut,
        }),
        [isReady, refreshSession, session, signOut, status]
    );

    return <AuthSessionContext.Provider value={value}>{children}</AuthSessionContext.Provider>;
}

export function useAuthSession(): AuthSessionContextValue {
    const context = useContext(AuthSessionContext);

    if (!context) {
        throw new Error("useAuthSession must be used within an AuthSessionProvider");
    }

    return context;
}
