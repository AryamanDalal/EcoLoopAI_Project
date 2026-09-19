// Anchor styled as a button, rendered through next/link so navigation stays
// client-side. Extra props (aria-*, target, rel, ...) are forwarded to <Link>;
// NavLinkBar relies on this for aria-current / aria-label.

import Link from "next/link";
import React from "react";
import { LinkButtonProps, LinkButtonVariant } from "./LinkButton.types";

export const LinkButton: React.FC<LinkButtonProps> = ({
    variant = LinkButtonVariant.PRIMARY,
    children,
    href,
    className = "",
    ...rest
}) => {
    const baseClasses =
        "px-4 py-2 rounded focus:outline-none inline-block text-center transition-all duration-200";
    const variantClass = {
        [LinkButtonVariant.PRIMARY]:
            "bg-blue-500 text-white hover:bg-blue-400 hover:shadow-lg hover:shadow-blue-500/25 active:translate-y-px",
        [LinkButtonVariant.NAV_BAR]:
            "inline-flex items-center rounded-full border border-white/25 bg-black/35 px-4 py-2 text-sm font-semibold text-white shadow-sm backdrop-blur transition-all duration-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/80 hover:border-white/50 hover:bg-white/30 hover:shadow-lg hover:shadow-white/5 md:text-base",
        [LinkButtonVariant.HIGHLIGHT]:
            "inline-flex items-center justify-center rounded-full bg-[#BFC9D1] px-6 py-3 text-sm font-semibold text-slate-900/90 shadow-sm transition-all duration-200 hover:brightness-115 hover:shadow-lg hover:shadow-white/10 active:translate-y-px md:text-base",
    }[variant];

    return (
        <Link href={href} className={`${baseClasses} ${variantClass} ${className}`} {...rest}>
            {children}
        </Link>
    );
};
