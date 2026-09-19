// Client-side mirrors of the LoRA response schemas in
// backend/app/api/v1/schemas/lora_schemas.py. Field names and optionality
// follow the backend; nothing is listed here that the API does not return, so
// a field appearing in this file is a promise that the UI can read it.

/** Mirrors LoraModelResponse. */
export interface LoraModel {
    id: string;
    name: string;
    description?: string | null;
    trigger_word?: string | null;
    source_type: "replicate_trained" | "huggingface" | "system_default";
    model_type: "flux" | "sdxl";
    weights_url?: string | null;
    external_url?: string | null;
    thumbnail_url?: string | null;
    version: number;
    parent_model_id?: string | null;
    is_owner: boolean;
    created_at: string;
}

/** Mirrors TrainingUploadItemResponse. */
export interface TrainingUploadItem {
    index: number;
    original_filename: string;
    url: string;
    caption?: string | null;
}

/** Mirrors TrainingPairRequest (request body, not a response). */
export interface TrainingPairInput {
    image_url: string;
    caption: string;
    /** The user's original filename, kept so training records show a real name. */
    original_filename?: string | null;
}

/** Mirrors TrainingImageResponse. */
export interface TrainingImage {
    image_url: string;
    caption?: string | null;
    original_filename?: string | null;
}

/** Lifecycle states of a training job (backend TrainingJobStatus enum). */
export type TrainingStatus =
    | "pending"
    | "uploading"
    | "queued"
    | "processing"
    | "succeeded"
    | "failed"
    | "cancelled";

/** Mirrors TrainingJobResponse. */
export interface TrainingJob {
    id: string;
    model_name: string;
    trigger_word: string;
    model_type: "flux" | "sdxl";
    status: TrainingStatus;
    progress?: number | null;
    error_message?: string | null;
    estimated_cost?: number | null;
    actual_cost?: number | null;
    created_at: string;
    started_at?: string | null;
    completed_at?: string | null;
    output_model_id?: string | null;
    parent_lora_model_id?: string | null;
}

/** Mirrors HFValidationResponse. */
export interface HFValidationResult {
    is_valid: boolean;
    model_type?: "flux" | "sdxl" | null;
    suggested_name?: string | null;
    suggested_trigger_word?: string | null;
    weights_file?: string | null;
    error_message?: string | null;
    repo_info?: Record<string, unknown> | null;
}
