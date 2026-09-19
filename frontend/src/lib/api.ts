// Typed HTTP client for the EcoLoop backend.
//
// The base URL comes from resolveApiUrl() (lib/config.ts) and already includes
// the "/api/v1" prefix, so every path passed to apiFetch is relative to it
// ("/auth/me", not "/api/v1/auth/me"). apiFetch adds a timeout and structured
// console logging; handleJsonResponse normalises FastAPI {detail} errors into
// ApiError, carrying the backend's X-Request-ID so users can quote it, and
// clears the stored bearer token on 401 so the session provider logs out.

import { resolveApiUrl } from "@/lib/config";
import { clearAuthToken, withAuthHeaders } from "@/lib/auth";
import type { UserProfile } from "@/types/user";
import type {
    HFValidationResult,
    LoraModel,
    TrainingImage,
    TrainingJob,
    TrainingPairInput,
    TrainingUploadItem,
} from "@/types/lora";

// 10 minutes: the LoRA endpoints upload many images and build a ZIP before
// Replicate answers, and a premature client abort would orphan that work.
const REQUEST_TIMEOUT_MS = 600_000;

export class ApiError extends Error {
    status: number;
    requestId: string | null;
    url: string;

    constructor(message: string, status: number, requestId: string | null, url: string) {
        super(message);
        this.name = "ApiError";
        this.status = status;
        this.requestId = requestId;
        this.url = url;
    }
}

/**
 * Human-readable message for any error thrown by this module, with the
 * backend's request id appended when one is known so users can quote it in a
 * bug report and it can be matched against server logs.
 */
export function formatApiError(error: unknown): string {
    if (error instanceof ApiError && error.requestId) {
        return `${error.message} (request ID: ${error.requestId})`;
    }
    return error instanceof Error ? error.message : String(error);
}

export interface ImageForDisplayResponse {
    id: string;
    url: string;
    description: string | null;
    created_at: string;
}

export interface ImagesListForModelOverviewResponse {
    images: ImageForDisplayResponse[];
    total: number;
}

export interface SessionResponse {
    user_id: string;
    email: string;
    role: string;
    auth_source: string;
}

export interface LoginResponse {
    access_token: string;
    token_type: string;
    user_id: string;
    email: string;
    role: string;
    auth_source: string;
}

export interface MessageResponse {
    message: string;
}

export interface RatingSubmissionResponse {
    image_id: string;
    rating_value: number;
    average_human_rating: number;
    total_ratings: number;
}

export type UploadModerationStatus = "clip_passed" | "clip_failed" | "pending_clip";

export interface UploadImageResponse {
    image_id: string;
    public_url: string;
    status: UploadModerationStatus;
    clip_score: number | null;
    message: string;
}

export interface GenerateImageRequest {
    prompt: string;
    species_name: string | null;
    is_freeform: boolean;
    lora_model_id: string | null;
}

/** Mirrors GenerateImageAcceptedResponse: the id to follow over SSE or polling. */
export interface GenerateImageAcceptedResponse {
    generation_id: string;
    status: string;
}

type ApiFetchInit = RequestInit & {
    timeoutMs?: number;
};

function getErrorMessage(detail: unknown, status: number): string {
    if (typeof detail === "string" && detail.trim()) {
        return detail;
    }

    if (detail && typeof detail === "object" && "detail" in detail) {
        const responseDetail = detail.detail;
        if (typeof responseDetail === "string" && responseDetail.trim()) {
            return responseDetail;
        }
    }

    return `Request failed (${status})`;
}

function formatRequestContext(requestId: string | null): string {
    return requestId ? ` [request_id=${requestId}]` : "";
}

function buildApiUrl(baseUrl: string, path: string): string {
    return `${baseUrl}${path.startsWith("/") ? path : `/${path}`}`;
}

/**
 * fetch() against the API base URL with a timeout and request logging.
 * Network failures and timeouts are thrown as ApiError with status 0; HTTP
 * error statuses are returned as-is for handleJsonResponse to interpret.
 */
export async function apiFetch(path: string, init: ApiFetchInit = {}): Promise<Response> {
    const baseUrl = await resolveApiUrl();
    const url = buildApiUrl(baseUrl, path);
    const controller = new AbortController();
    const timeoutMs = init.timeoutMs ?? REQUEST_TIMEOUT_MS;
    const startedAt = globalThis.performance?.now?.() ?? Date.now();
    const timeoutId = globalThis.setTimeout(() => controller.abort(), timeoutMs);

    try {
        const response = await fetch(url, {
            ...init,
            signal: controller.signal,
        });
        const durationMs = Math.round((globalThis.performance?.now?.() ?? Date.now()) - startedAt);
        const requestId = response.headers.get("x-request-id");

        console.info("[api]", {
            method: init.method ?? "GET",
            url,
            status: response.status,
            durationMs,
            requestId,
        });

        return response;
    } catch (error) {
        const durationMs = Math.round((globalThis.performance?.now?.() ?? Date.now()) - startedAt);
        let message: string;
        if (error instanceof DOMException && error.name === "AbortError") {
            message = `Request timed out after ${timeoutMs}ms`;
        } else {
            message = error instanceof Error ? error.message : String(error);
        }

        console.error("[api] Request failed", {
            method: init.method ?? "GET",
            url,
            durationMs,
            message,
        });
        throw new ApiError(message, 0, null, url);
    } finally {
        globalThis.clearTimeout(timeoutId);
    }
}

async function handleJsonResponse<T>(response: Response): Promise<T> {
    const requestId = response.headers.get("x-request-id");

    if (!response.ok) {
        if (response.status === 401) {
            console.warn("[api] 401 response — clearing auth token", response.url);
            clearAuthToken();
        }

        const detail = await response.json().catch(() => null);
        const message = getErrorMessage(detail, response.status);
        console.error(
            `[api] ${response.status} ${response.url}: ${message}${formatRequestContext(requestId)}`
        );
        throw new ApiError(message, response.status, requestId, response.url);
    }
    return response.json() as Promise<T>;
}

export const apiService = {
    async getImagesBySpecies(
        speciesName: string,
        amount = 4,
        options?: {
            statuses?: string[];
        }
    ): Promise<ImagesListForModelOverviewResponse> {
        const params = new URLSearchParams({
            species_name: speciesName,
            amount: String(amount),
        });

        for (const status of options?.statuses ?? []) {
            params.append("status", status);
        }

        const response = await apiFetch(`/images/species?${params.toString()}`, {
            headers: withAuthHeaders(),
        });
        return handleJsonResponse(response);
    },

    /** Starts a generation; progress arrives over SSE (see useImageGenerationSSE). */
    async generateImage(payload: GenerateImageRequest): Promise<GenerateImageAcceptedResponse> {
        const response = await apiFetch("/images/generate", {
            method: "POST",
            headers: withAuthHeaders({ "Content-Type": "application/json" }),
            body: JSON.stringify(payload),
        });
        return handleJsonResponse(response);
    },

    async submitRating(payload: {
        image_id: string;
        rating_value: number;
    }): Promise<RatingSubmissionResponse> {
        const response = await apiFetch("/ratings", {
            method: "POST",
            headers: withAuthHeaders({ "Content-Type": "application/json" }),
            body: JSON.stringify(payload),
        });
        return handleJsonResponse(response);
    },

    async getUserRatings(imageIds: string[]): Promise<{ ratings: Record<string, number> }> {
        const response = await apiFetch("/ratings/mine", {
            method: "POST",
            headers: withAuthHeaders({ "Content-Type": "application/json" }),
            body: JSON.stringify({ image_ids: imageIds }),
        });
        return handleJsonResponse(response);
    },

    async submitContact(payload: {
        name: string;
        email: string;
        subject: string;
        message: string;
    }): Promise<{ id: string; created_at: string }> {
        const response = await apiFetch("/contact", {
            method: "POST",
            headers: withAuthHeaders({ "Content-Type": "application/json" }),
            body: JSON.stringify(payload),
        });
        return handleJsonResponse(response);
    },

    async login(payload: { email: string; password: string }): Promise<LoginResponse> {
        const response = await apiFetch("/auth/login", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
        });
        return handleJsonResponse(response);
    },

    async register(payload: {
        email: string;
        password: string;
        confirm_password: string;
        display_name: string;
    }): Promise<UserProfile> {
        const response = await apiFetch("/users/register", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
        });
        return handleJsonResponse(response);
    },

    async verifyEmail(token: string): Promise<MessageResponse> {
        const response = await apiFetch("/users/verify-email", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ token }),
        });
        return handleJsonResponse(response);
    },

    /** Completes an admin invite: sets the invited account's password and activates it. */
    async acceptInvite(token: string, password: string): Promise<MessageResponse> {
        const response = await apiFetch("/users/accept-invite", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ token, password }),
        });
        return handleJsonResponse(response);
    },

    async getCurrentSession(): Promise<SessionResponse> {
        const response = await apiFetch("/auth/me", {
            headers: withAuthHeaders(),
            cache: "no-store",
        });
        return handleJsonResponse(response);
    },

    async getProfile(): Promise<UserProfile> {
        const response = await apiFetch("/users/profile", {
            headers: withAuthHeaders(),
            cache: "no-store",
        });
        return handleJsonResponse(response);
    },

    async updateProfile(payload: {
        display_name: string;
        username: string | null;
        organization: string | null;
        bio: string | null;
    }): Promise<UserProfile> {
        const response = await apiFetch("/users/profile", {
            method: "PUT",
            headers: withAuthHeaders({ "Content-Type": "application/json" }),
            body: JSON.stringify(payload),
        });
        return handleJsonResponse(response);
    },

    async uploadImage(formData: FormData): Promise<UploadImageResponse> {
        const response = await apiFetch("/uploads", {
            method: "POST",
            headers: withAuthHeaders(),
            body: formData,
        });
        return handleJsonResponse(response);
    },

    // LoRA models and training

    async listLoraModels(): Promise<{ models: LoraModel[] }> {
        const response = await apiFetch("/lora/models", {
            headers: withAuthHeaders(),
        });
        return handleJsonResponse(response);
    },

    async getTrainingImages(modelId: string): Promise<{ items: TrainingImage[]; total: number }> {
        const response = await apiFetch(`/lora/models/${modelId}/training-images`, {
            headers: withAuthHeaders(),
        });
        return handleJsonResponse(response);
    },

    async validateHuggingFace(repoId: string): Promise<HFValidationResult> {
        const response = await apiFetch("/lora/models/validate-hf", {
            method: "POST",
            headers: withAuthHeaders({ "Content-Type": "application/json" }),
            body: JSON.stringify({ hf_repo_id: repoId }),
        });
        return handleJsonResponse(response);
    },

    async importHuggingFace(data: {
        repo_id: string;
        name: string;
        trigger_word: string;
        model_type: "flux" | "sdxl";
    }): Promise<LoraModel> {
        const response = await apiFetch("/lora/models/import-hf", {
            method: "POST",
            headers: withAuthHeaders({ "Content-Type": "application/json" }),
            body: JSON.stringify({
                hf_repo_id: data.repo_id,
                model_name: data.name,
                trigger_word: data.trigger_word,
                model_type: data.model_type,
            }),
        });
        return handleJsonResponse(response);
    },

    async uploadTrainingImages(
        files: File[],
        captionsFile?: File | null
    ): Promise<{ urls: string[]; items: TrainingUploadItem[]; count: number }> {
        const formData = new FormData();
        files.forEach((file) => formData.append("files", file));
        if (captionsFile) {
            formData.append("captions_file", captionsFile);
        }
        const response = await apiFetch("/lora/training/upload-images", {
            method: "POST",
            headers: withAuthHeaders(),
            body: formData,
        });
        return handleJsonResponse(response);
    },

    async startTraining(data: {
        model_name: string;
        trigger_word: string;
        model_type: "flux" | "sdxl";
        image_urls?: string[];
        training_pairs?: TrainingPairInput[];
        parent_lora_model_id?: string;
    }): Promise<{ job: TrainingJob }> {
        const response = await apiFetch("/lora/training/start", {
            method: "POST",
            headers: withAuthHeaders({ "Content-Type": "application/json" }),
            body: JSON.stringify(data),
        });
        return handleJsonResponse(response);
    },

    async getTrainingJob(jobId: string): Promise<TrainingJob> {
        const response = await apiFetch(`/lora/training/${jobId}`, {
            headers: withAuthHeaders(),
        });
        return handleJsonResponse(response);
    },

    async listTrainingJobs(): Promise<{ jobs: TrainingJob[] }> {
        const response = await apiFetch("/lora/training", {
            headers: withAuthHeaders(),
        });
        return handleJsonResponse(response);
    },

    async cancelTraining(jobId: string): Promise<{ message: string }> {
        const response = await apiFetch(`/lora/training/${jobId}/cancel`, {
            method: "POST",
            headers: withAuthHeaders(),
        });
        return handleJsonResponse(response);
    },
};
