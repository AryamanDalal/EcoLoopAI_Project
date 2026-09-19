// Native <button> with the shared variant styles. `loading` disables the button and
// swaps its label so forms cannot be double-submitted; other props pass through.

import React from "react";
import { ButtonVariant, SimpleButtonProps } from "./SimpleButton.types";

export const SimpleButton = ({
    variant = ButtonVariant.PRIMARY,
    children,
    loading = false,
    className = "",
    ...rest
}: SimpleButtonProps) => {
    const baseClasses =
        "px-4 py-2 rounded cursor-pointer transition-all duration-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400/60 focus-visible:ring-offset-2 focus-visible:ring-offset-slate-950 disabled:cursor-not-allowed disabled:opacity-50";
    const variantClass = {
        [ButtonVariant.PRIMARY]:
            "bg-blue-500 text-white hover:bg-blue-400 hover:shadow-lg hover:shadow-blue-500/25 active:translate-y-px",
        [ButtonVariant.SECONDARY]:
            "bg-gray-500 text-white hover:bg-gray-400 hover:shadow-lg hover:shadow-gray-500/20 active:translate-y-px",
        [ButtonVariant.TERTIARY]:
            "bg-transparent text-blue-500 hover:text-blue-400 hover:bg-blue-500/10 active:translate-y-px",
    }[variant];

    return (
        <button
            className={`${baseClasses} ${variantClass} ${className}`}
            disabled={loading}
            {...rest}
        >
            {loading ? "Loading..." : children}
        </button>
    );
};
