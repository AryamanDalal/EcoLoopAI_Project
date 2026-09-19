"use client";

// Colored pill for a LoRA training job status. In-flight statuses pulse; terminal
// ones are static. Unknown statuses fall back to the "pending" style so a new
// backend status never renders an unstyled badge.

import type { StatusBadgeProps, TrainingStatus } from "./StatusBadge.types";

const STATUS_CONFIG: Record<
    TrainingStatus,
    { bg: string; text: string; dotColor: string; pulse: boolean }
> = {
    pending: {
        bg: "bg-yellow-500/20",
        text: "text-yellow-300",
        dotColor: "bg-yellow-400",
        pulse: true,
    },
    uploading: {
        bg: "bg-orange-500/20",
        text: "text-orange-300",
        dotColor: "bg-orange-400",
        pulse: true,
    },
    queued: {
        bg: "bg-blue-500/20",
        text: "text-blue-300",
        dotColor: "bg-blue-400",
        pulse: true,
    },
    processing: {
        bg: "bg-cyan-500/20",
        text: "text-cyan-300",
        dotColor: "bg-cyan-400",
        pulse: true,
    },
    succeeded: {
        bg: "bg-green-500/20",
        text: "text-green-300",
        dotColor: "bg-green-400",
        pulse: false,
    },
    failed: {
        bg: "bg-red-500/20",
        text: "text-red-300",
        dotColor: "bg-red-400",
        pulse: false,
    },
    cancelled: {
        bg: "bg-gray-500/20",
        text: "text-gray-300",
        dotColor: "bg-gray-400",
        pulse: false,
    },
};

export const StatusBadge = ({ status, className = "" }: StatusBadgeProps) => {
    const cfg = STATUS_CONFIG[status] ?? STATUS_CONFIG.pending;

    return (
        <span
            className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium ${cfg.bg} ${cfg.text} ${className}`}
        >
            <span className="relative flex h-2 w-2">
                {cfg.pulse && (
                    <span
                        className={`absolute inline-flex h-full w-full animate-ping rounded-full ${cfg.dotColor} opacity-75`}
                    />
                )}
                <span className={`relative inline-flex h-2 w-2 rounded-full ${cfg.dotColor}`} />
            </span>
            {status}
        </span>
    );
};
