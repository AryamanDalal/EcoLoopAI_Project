// Prop and variant types for the LinkButton atom.

import type React from "react";

export enum LinkButtonVariant {
    PRIMARY = "primary",
    NAV_BAR = "nav_bar",
    HIGHLIGHT = "highlight",
}

export interface LinkButtonProps extends React.AnchorHTMLAttributes<HTMLAnchorElement> {
    variant?: LinkButtonVariant;
    children: React.ReactNode;
    href: string;
}
