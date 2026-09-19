"use client";

// Small translucent pill used for prompt tags and metadata labels.

export default function TagChip({ children }: { children: React.ReactNode }) {
    return (
        <span className="px-2 py-1 rounded-full text-xs bg-white/10 border border-white/15 text-white/85">
            {children}
        </span>
    );
}
