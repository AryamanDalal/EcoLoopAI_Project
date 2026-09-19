"use client";

// Community image upload form: species, consent, notes and a single image file,
// posted as multipart/form-data. After upload it shows the backend moderation
// outcome (CLIP pass/fail/pending) alongside a preview of the stored file.

import { useState, type FormEvent } from "react";
import { SPECIES } from "@/data/species";
import {
    ApiError,
    apiService,
    type UploadImageResponse,
    type UploadModerationStatus,
} from "@/lib/api";

type UploadFormProps = {
    className?: string;
};

function getResultTitle(status?: UploadModerationStatus): string {
    switch (status) {
        case "clip_passed":
            return "Upload accepted";
        case "clip_failed":
            return "Upload flagged for review";
        case "pending_clip":
            return "Upload pending review";
        default:
            return "Upload submitted";
    }
}

function getResultMessage(result: UploadImageResponse): string {
    if (result.message) {
        return result.message;
    }

    switch (result.status) {
        case "clip_passed":
            return "Your image passed automated moderation and is ready for the next review step.";
        case "clip_failed":
            return "Your image was uploaded, but automated moderation flagged it for manual review.";
        case "pending_clip":
            return "Your image was uploaded successfully. Automated moderation is still running.";
        default:
            return "Your upload was received successfully. Moderation details are not available yet.";
    }
}

function getResultClasses(status?: UploadModerationStatus): string {
    switch (status) {
        case "clip_passed":
            return "border-emerald-300/40 bg-emerald-500/15 text-emerald-50";
        case "clip_failed":
            return "border-rose-300/40 bg-rose-500/15 text-rose-50";
        case "pending_clip":
            return "border-amber-300/40 bg-amber-500/15 text-amber-50";
        default:
            return "border-cyan-300/40 bg-cyan-500/15 text-cyan-50";
    }
}

function formatClipScore(score: UploadImageResponse["clip_score"] | undefined): string | null {
    if (score === null || score === undefined) {
        return null;
    }

    const numericScore = typeof score === "number" ? score : Number(score);
    if (!Number.isFinite(numericScore)) {
        return null;
    }

    return numericScore.toFixed(3);
}

export function UploadForm({ className }: UploadFormProps) {
    const [speciesId, setSpeciesId] = useState("");
    const [notes, setNotes] = useState("");
    const [consent, setConsent] = useState("creative_commons");
    const [fileName, setFileName] = useState<string | null>(null);
    const [file, setFile] = useState<File | null>(null);
    const [submitError, setSubmitError] = useState<string | null>(null);
    const [uploadResult, setUploadResult] = useState<UploadImageResponse | null>(null);
    const [previewLoadFailed, setPreviewLoadFailed] = useState(false);
    const [isSubmitting, setIsSubmitting] = useState(false);

    const selectedSpecies = speciesId ? SPECIES.find((entry) => entry.id === speciesId) : undefined;

    const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
        event.preventDefault();
        if (!file) {
            setSubmitError("Please choose a file to upload.");
            setUploadResult(null);
            return;
        }

        const formData = new FormData();
        formData.append("consent", consent);
        if (notes) formData.append("notes", notes);
        if (speciesId && selectedSpecies) {
            formData.append("species_name", selectedSpecies.common);
        }
        formData.append("file", file, file.name);

        setIsSubmitting(true);
        setSubmitError(null);
        setUploadResult(null);
        setPreviewLoadFailed(false);

        try {
            const result = await apiService.uploadImage(formData);
            setUploadResult(result);
            setSpeciesId("");
            setNotes("");
            setConsent("creative_commons");
            setFile(null);
            setFileName(null);
        } catch (error) {
            console.error(error);
            let message = "Upload failed. Please try again.";
            if (error instanceof ApiError && error.requestId) {
                message = `${error.message} (request ID: ${error.requestId})`;
            } else if (error instanceof Error) {
                message = error.message;
            }
            setSubmitError(message);
        } finally {
            setIsSubmitting(false);
        }
    };

    const formattedClipScore = formatClipScore(uploadResult?.clip_score);

    return (
        <form
            onSubmit={handleSubmit}
            className={["space-y-6 text-sm text-white", className].filter(Boolean).join(" ")}
            aria-label="upload whale imagery"
        >
            <div className="grid gap-4 md:grid-cols-2">
                <label className="space-y-2">
                    <span className="text-xs uppercase tracking-[0.35em] text-white/60">
                        Species
                    </span>
                    <select
                        value={speciesId}
                        onChange={(event) => setSpeciesId(event.target.value)}
                        className="w-full rounded-xl border border-white/20 bg-slate-950/40 px-4 py-3 text-white outline-none focus:border-cyan-200"
                    >
                        <option value="">Select species</option>
                        {SPECIES.map((entry) => (
                            <option key={entry.id} value={entry.id}>
                                {entry.common}
                            </option>
                        ))}
                    </select>
                </label>
                <label className="space-y-2">
                    <span className="text-xs uppercase tracking-[0.35em] text-white/60">
                        Consent
                    </span>
                    <select
                        value={consent}
                        onChange={(event) => setConsent(event.target.value)}
                        className="w-full rounded-xl border border-white/20 bg-slate-950/40 px-4 py-3 text-white outline-none focus:border-cyan-200"
                    >
                        <option value="creative_commons">Creative Commons</option>
                        <option value="licensed">Licensed</option>
                        <option value="internal_use">Internal only</option>
                    </select>
                </label>
            </div>

            <label className="block space-y-2">
                <span className="text-xs uppercase tracking-[0.35em] text-white/60">Notes</span>
                <textarea
                    value={notes}
                    onChange={(event) => setNotes(event.target.value)}
                    rows={4}
                    className="w-full rounded-xl border border-white/20 bg-slate-950/40 px-4 py-3 text-white outline-none focus:border-cyan-200"
                    placeholder="Equipment, capture context, or behavioral annotations"
                />
            </label>

            <label className="flex cursor-pointer flex-col rounded-2xl border border-dashed border-white/30 bg-slate-950/30 p-6 text-center transition hover:border-cyan-200/70">
                <input
                    type="file"
                    accept="image/jpeg,image/png,image/webp,image/gif"
                    className="hidden"
                    onChange={(event) => {
                        const selected = event.target.files?.[0] ?? null;
                        setFile(selected);
                        setFileName(selected?.name ?? null);
                    }}
                />
                <span className="text-base font-semibold">
                    {fileName ?? "Click to choose an image (JPEG, PNG, WebP or GIF)"}
                </span>
                <span className="mt-2 text-xs text-white/60">One image per upload</span>
            </label>

            <button
                type="submit"
                className="w-full rounded-2xl bg-cyan-300 px-6 py-3 text-base font-semibold text-slate-900 transition hover:bg-cyan-200 disabled:cursor-not-allowed disabled:bg-white/30"
                disabled={!file || isSubmitting}
            >
                {isSubmitting ? "Uploading..." : "Submit upload"}
            </button>

            {submitError && <p className="text-center text-xs text-red-300">{submitError}</p>}

            {uploadResult && (
                <div
                    className={`space-y-3 rounded-2xl border p-4 ${getResultClasses(uploadResult.status)}`}
                >
                    <div className="space-y-1">
                        <p className="text-sm font-semibold">
                            {getResultTitle(uploadResult.status)}
                        </p>
                        <p className="text-xs text-white/80">{getResultMessage(uploadResult)}</p>
                    </div>

                    <div className="flex flex-wrap gap-3 text-xs text-white/75">
                        {uploadResult.status && (
                            <span>Status: {uploadResult.status.replaceAll("_", " ")}</span>
                        )}
                        {formattedClipScore && <span>CLIP score: {formattedClipScore}</span>}
                    </div>

                    <div className="overflow-hidden rounded-2xl border border-white/15 bg-slate-950/40">
                        {!previewLoadFailed ? (
                            // public_url may point at any storage host, which next/image rejects
                            // unless every host is listed in remotePatterns, so a plain <img> is used.
                            // eslint-disable-next-line @next/next/no-img-element
                            <img
                                src={uploadResult.public_url}
                                alt="Uploaded whale imagery preview"
                                className="h-64 w-full object-cover"
                                onError={() => setPreviewLoadFailed(true)}
                            />
                        ) : (
                            <div className="flex h-64 items-center justify-center px-6 text-center text-xs text-white/70">
                                The uploaded file could not be previewed inline. Open it directly to
                                inspect the returned URL.
                            </div>
                        )}
                    </div>

                    <a
                        href={uploadResult.public_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex text-xs font-medium underline underline-offset-4"
                    >
                        View uploaded file
                    </a>
                </div>
            )}
        </form>
    );
}
