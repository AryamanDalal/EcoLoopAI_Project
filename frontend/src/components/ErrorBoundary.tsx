"use client";

// Top-level React error boundary for unhandled render errors. Logs the error with
// its component stack, shows a reload card instead of a blank page and surfaces
// the error message only in development.

import React, { Component, type ErrorInfo, type ReactNode } from "react";

interface Props {
    children: ReactNode;
}

interface State {
    hasError: boolean;
    error: Error | null;
}

export class ErrorBoundary extends Component<Props, State> {
    constructor(props: Props) {
        super(props);
        this.state = { hasError: false, error: null };
    }

    static getDerivedStateFromError(error: Error): State {
        return { hasError: true, error };
    }

    componentDidCatch(error: Error, errorInfo: ErrorInfo): void {
        console.error(
            "[ErrorBoundary] Uncaught error:",
            error,
            "\nComponent stack:",
            errorInfo.componentStack
        );
    }

    handleReload = (): void => {
        this.setState({ hasError: false, error: null });
        window.location.reload();
    };

    render(): ReactNode {
        if (this.state.hasError) {
            return (
                <div className="flex min-h-screen items-center justify-center bg-slate-950 px-6 text-white">
                    <div className="w-full max-w-md space-y-6 rounded-3xl border border-white/15 bg-white/5 p-8 text-center shadow-xl backdrop-blur">
                        <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-full bg-red-500/20">
                            <svg
                                viewBox="0 0 24 24"
                                width="32"
                                height="32"
                                fill="none"
                                stroke="currentColor"
                                strokeWidth="2"
                                className="text-red-400"
                            >
                                <circle cx="12" cy="12" r="10" />
                                <line x1="12" y1="8" x2="12" y2="12" />
                                <line x1="12" y1="16" x2="12.01" y2="16" />
                            </svg>
                        </div>
                        <h1 className="text-2xl font-semibold">Something went wrong</h1>
                        <p className="text-sm text-white/70">
                            An unexpected error occurred. Please try reloading the page.
                        </p>
                        {process.env.NODE_ENV === "development" && this.state.error && (
                            <pre className="mt-4 max-h-40 overflow-auto rounded-xl border border-white/10 bg-slate-900/80 p-3 text-left text-xs text-red-300">
                                {this.state.error.message}
                            </pre>
                        )}
                        <button
                            onClick={this.handleReload}
                            className="w-full rounded-2xl bg-cyan-300 px-6 py-3 text-base font-semibold text-slate-900 transition hover:bg-cyan-200 hover:shadow-lg hover:shadow-cyan-300/20 active:translate-y-px"
                        >
                            Reload page
                        </button>
                    </div>
                </div>
            );
        }

        return this.props.children;
    }
}
