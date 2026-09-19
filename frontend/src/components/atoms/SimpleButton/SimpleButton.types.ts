// Prop and variant types for the SimpleButton atom.

import type React from "react";

export enum ButtonVariant {
    PRIMARY = "primary",
    SECONDARY = "secondary",
    TERTIARY = "tertiary",
}

export interface SimpleButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
    variant?: ButtonVariant;
    children: React.ReactNode;
    loading?: boolean;
}
