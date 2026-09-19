// Labeled text input with inline error display. A single style is used everywhere;
// pass `multiline` to render a <textarea> (4 rows) instead of an <input>. Remaining
// props are forwarded to the underlying element.

import React from "react";
import { InputProps } from "./Input.types";

export const Input: React.FC<InputProps> = ({
    label,
    error,
    multiline = false,
    className = "",
    id,
    ...props
}) => {
    // Associates the label with the field (getByLabel / screen readers) when the
    // caller does not pass an id.
    const generatedId = React.useId();
    const inputId = id ?? generatedId;

    const baseClasses =
        "px-3 py-2 rounded focus:outline-none transition-colors w-full resize-none border bg-ocean-900 text-white border-ocean-600";

    const errorClasses = error ? "border-red-500 focus:ring-red-500 focus:border-red-500" : "";

    const classes = `${baseClasses} ${errorClasses} ${className}`;

    const InputComponent = multiline ? "textarea" : "input";

    return (
        <div className="w-full">
            {label && (
                <label htmlFor={inputId} className="block text-sm font-medium text-white mb-2">
                    {label}
                </label>
            )}
            <InputComponent
                id={inputId}
                className={classes}
                {...(InputComponent === "textarea" ? { rows: 4 } : {})}
                {...props}
            />
            {error && <p className="mt-1 text-sm text-red-600">{error}</p>}
        </div>
    );
};
