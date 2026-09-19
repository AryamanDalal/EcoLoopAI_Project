// Types for the StatusBadge atom. TrainingStatus is the shared training-job
// status union from src/types/lora.ts, re-exported so callers can import it
// alongside the props.

import type { TrainingStatus } from "@/types/lora";

export type { TrainingStatus };

export interface StatusBadgeProps {
    status: TrainingStatus;
    className?: string;
}
