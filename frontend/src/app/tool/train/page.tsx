"use client";

// LoRA model training page. Renders as four tabbed sub-forms (see TabType):
// - "import": HuggingFaceImportForm — validates that a HuggingFace *model* repo
//   contains LoRA weights (.safetensors), then registers it as a usable model via
//   the backend (no training run, no local image upload).
// - "train": TrainingForm — trains a brand-new model from images uploaded here.
// - "retrain": RetrainForm — starts a new version of an existing model, combining
//   its original training images with newly added ones.
// - "jobs": TrainingJobsList — live view of in-flight/past training jobs, updated
//   via the useTrainingSSE hook (server-sent events) rather than polling.
//
// Dataset size rule: both new-model training and retraining require a *combined*
// dataset of MIN_TRAINING_IMAGES..MAX_TRAINING_IMAGES images (enforced through
// useTrainingFileItems' maxItems and the checks before submit) — too few images
// produces a poor LoRA, too many is capped to keep training time/cost bounded.
// For retraining, the limit applies to the original images plus newly added
// ones together, not the new images alone.
//
// Caption-mode branching (CaptionMode, in TrainingForm/RetrainForm): captions can
// be provided "inline" (typed per-image in the UI) or via "file" (a single CSV
// mapping each image filename to a caption). The two modes are mutually
// exclusive per submission — see buildInlineTrainingPairs vs.
// buildManifestTrainingPairs, and the captionMode checks just before submit that
// validate whichever mode is active (every image needs a non-empty inline
// caption, or a caption file must be attached).
//
// File layout (kept in one module for now): constants and pure helpers, shared
// hooks, shared presentational pieces, the page shell (TrainPage), then one
// component per tab, then the jobs list.

import { useState, useCallback, useEffect, useRef } from "react";
import { NavLinkBar } from "@/components/organisms/NavLinkBar";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { apiService } from "@/lib/api";
import { StatusBadge } from "@/components/atoms/StatusBadge";
import { useTrainingSSE } from "@/hooks/useTrainingSSE";
import type {
    TrainingJob,
    HFValidationResult,
    LoraModel,
    TrainingImage,
    TrainingPairInput,
    TrainingUploadItem,
} from "@/types/lora";

// ---- Constants and pure helpers ----

type TabType = "import" | "train" | "retrain" | "jobs";
type CaptionMode = "inline" | "file";
type ModelType = "flux" | "sdxl";
const ACCEPTED_TRAINING_IMAGE_TYPES = new Set(["image/jpeg", "image/png", "image/webp"]);
const MIN_TRAINING_IMAGES = 10;
const MAX_TRAINING_IMAGES = 20;
// Display-only estimates; keep in sync with flux_training_cost_estimate /
// sdxl_training_cost_estimate in backend/app/core/settings.py, which the backend
// records on each job as estimated_cost. No endpoint returns the per-model-type
// estimate before a job exists, so the labels are duplicated here.
const TRAINING_COST_LABEL: Record<ModelType, string> = { flux: "~$1.50", sdxl: "~$0.70" };

interface TrainingFileItem {
    file: File;
    previewUrl: string;
    caption: string;
    uploadedUrl?: string;
}

function buildInlineTrainingPairs(trainingItems: TrainingFileItem[]): TrainingPairInput[] {
    const pairs = trainingItems.map((item) => ({
        image_url: item.uploadedUrl?.trim() || "",
        caption: item.caption.trim(),
        original_filename: item.file.name,
    }));

    if (pairs.some((pair) => !pair.image_url || !pair.caption)) {
        throw new Error("Every training image must include an uploaded URL and caption.");
    }

    return pairs;
}

function buildManifestTrainingPairs(uploadedItems: TrainingUploadItem[]): TrainingPairInput[] {
    const pairs = uploadedItems.map((item) => ({
        image_url: item.url,
        caption: item.caption?.trim() || "",
        original_filename: item.original_filename,
    }));

    if (pairs.some((pair) => !pair.caption)) {
        throw new Error("The caption CSV must provide a caption for every uploaded image.");
    }

    return pairs;
}

function getSuggestedRetrainName(model: LoraModel): string {
    const nextVersion = (model.version ?? 1) + 1;
    return `${model.name}-v${nextVersion}`;
}

// ---- Shared hooks ----

/**
 * Owns the list of locally selected training images (with object-URL previews
 * and captions) and enforces `maxItems`. Rejected files and limit overflows are
 * reported through `onError` rather than thrown.
 */
function useTrainingFileItems(maxItems: number, onError: (message: string | null) => void) {
    const [trainingItems, setTrainingItems] = useState<TrainingFileItem[]>([]);
    // trainingItemsRef mirrors trainingItems so (a) the unmount cleanup below can
    // revoke the latest preview object URLs and (b) submit handlers can read the
    // current list after an await without stale-closure risk. The effect keeps it
    // in sync after every render; the direct assignments in clear/replace exist so
    // a caller can rely on the ref immediately, before the next render.
    const trainingItemsRef = useRef<TrainingFileItem[]>([]);

    useEffect(() => {
        trainingItemsRef.current = trainingItems;
    }, [trainingItems]);

    useEffect(() => {
        return () => {
            trainingItemsRef.current.forEach((item) => URL.revokeObjectURL(item.previewUrl));
        };
    }, []);

    const clearTrainingItems = useCallback(() => {
        setTrainingItems((prev) => {
            prev.forEach((item) => URL.revokeObjectURL(item.previewUrl));
            return [];
        });
        trainingItemsRef.current = [];
    }, []);

    const replaceTrainingItems = useCallback((nextItems: TrainingFileItem[]) => {
        trainingItemsRef.current = nextItems;
        setTrainingItems(nextItems);
    }, []);

    const appendFiles = useCallback(
        (selectedFiles: File[]) => {
            const accepted = selectedFiles.filter((file) =>
                ACCEPTED_TRAINING_IMAGE_TYPES.has(file.type)
            );
            const rejected = selectedFiles.filter(
                (file) => !ACCEPTED_TRAINING_IMAGE_TYPES.has(file.type)
            );

            if (rejected.length > 0) {
                onError(
                    `Unsupported file(s) skipped (only JPG, PNG, WebP): ${rejected
                        .map((file) => file.name)
                        .join(", ")}`
                );
            }

            setTrainingItems((prev) => {
                const availableSlots = Math.max(0, maxItems - prev.length);

                if (accepted.length > availableSlots) {
                    const limitMessage =
                        maxItems === 0
                            ? `This retraining run already uses the ${MAX_TRAINING_IMAGES}-image limit.`
                            : `You can add up to ${maxItems} image${maxItems === 1 ? "" : "s"} in this section.`;
                    onError(limitMessage);
                }

                if (availableSlots <= 0) {
                    return prev;
                }

                const acceptedToAdd = accepted.slice(0, availableSlots);
                if (acceptedToAdd.length === 0) {
                    return prev;
                }

                return [
                    ...prev,
                    ...acceptedToAdd.map((file) => ({
                        file,
                        previewUrl: URL.createObjectURL(file),
                        caption: "",
                        uploadedUrl: undefined,
                    })),
                ];
            });
        },
        [maxItems, onError]
    );

    const removeFile = useCallback((index: number) => {
        setTrainingItems((prev) => {
            const item = prev[index];
            if (item) {
                URL.revokeObjectURL(item.previewUrl);
            }
            return prev.filter((_, itemIndex) => itemIndex !== index);
        });
    }, []);

    const updateCaption = useCallback((index: number, caption: string) => {
        setTrainingItems((prev) => {
            return prev.map((item, itemIndex) =>
                itemIndex === index ? { ...item, caption } : item
            );
        });
    }, []);

    return {
        trainingItems,
        trainingItemsRef,
        replaceTrainingItems,
        clearTrainingItems,
        appendFiles,
        removeFile,
        updateCaption,
    };
}

/**
 * Uploads any training items that do not yet have a backend URL and returns the
 * list with `uploadedUrl` filled in, so a failed submit can be retried without
 * re-uploading images that already succeeded.
 */
function useTrainingImageUploads({
    replaceTrainingItems,
}: {
    replaceTrainingItems: (nextItems: TrainingFileItem[]) => void;
}) {
    const uploadMissingInlineTrainingItems = useCallback(
        async (items: TrainingFileItem[]): Promise<TrainingFileItem[]> => {
            const missingItems = items
                .map((item, index) => ({ item, index }))
                .filter(({ item }) => !item.uploadedUrl);

            if (missingItems.length === 0) {
                return items;
            }

            const uploadResult = await apiService.uploadTrainingImages(
                missingItems.map(({ item }) => item.file)
            );

            if (uploadResult.items.length !== missingItems.length) {
                throw new Error("Uploaded image count did not match the selected images.");
            }

            const uploadedUrlByIndex = new Map<number, string>();
            uploadResult.items.forEach((uploadedItem, uploadIndex) => {
                const localIndex = missingItems[uploadIndex]?.index;
                if (localIndex != null) {
                    uploadedUrlByIndex.set(localIndex, uploadedItem.url);
                }
            });

            const nextItems = items.map((item, index) =>
                uploadedUrlByIndex.has(index)
                    ? { ...item, uploadedUrl: uploadedUrlByIndex.get(index) }
                    : item
            );

            replaceTrainingItems(nextItems);
            return nextItems;
        },
        [replaceTrainingItems]
    );

    return { uploadMissingInlineTrainingItems };
}

// ---- Shared presentational pieces ----

interface FileDropzoneProps {
    fileInputRef: React.RefObject<HTMLInputElement | null>;
    onChange: (event: React.ChangeEvent<HTMLInputElement>) => void;
    onDrop: (event: React.DragEvent) => void;
    disabled?: boolean;
    label: string;
    sublabel: string;
}

function FileDropzone({
    fileInputRef,
    onChange,
    onDrop,
    disabled = false,
    label,
    sublabel,
}: FileDropzoneProps) {
    return (
        <div
            onDrop={disabled ? undefined : onDrop}
            onDragOver={disabled ? undefined : (event) => event.preventDefault()}
            onClick={() => {
                if (!disabled) {
                    fileInputRef.current?.click();
                }
            }}
            className={`rounded-lg border-2 border-dashed p-6 text-center transition ${
                disabled
                    ? "cursor-not-allowed border-white/10 bg-white/5 text-white/30"
                    : "cursor-pointer border-white/20 bg-white/5 hover:border-cyan-300/40 hover:bg-white/10"
            }`}
        >
            <input
                ref={fileInputRef}
                type="file"
                multiple
                accept="image/jpeg,image/png,image/webp"
                onChange={onChange}
                className="hidden"
                disabled={disabled}
            />
            <p className={disabled ? "text-white/40" : "text-white/70"}>{label}</p>
            <p className="mt-1 text-xs text-white/50">{sublabel}</p>
        </div>
    );
}

interface EditableTrainingItemsGridProps {
    items: TrainingFileItem[];
    onRemove: (index: number) => void;
    onCaptionChange: (index: number, caption: string) => void;
    captionPlaceholder?: string;
    /** Hide the per-image caption box when captions come from a CSV instead. */
    showCaptions?: boolean;
}

function EditableTrainingItemsGrid({
    items,
    onRemove,
    onCaptionChange,
    captionPlaceholder = "Describe this image for training",
    showCaptions = true,
}: EditableTrainingItemsGridProps) {
    return (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {items.map((item, index) => (
                <div
                    key={`${item.file.name}-${index}`}
                    className="rounded-lg border border-white/10 bg-white/5 p-3"
                >
                    <div className="group relative aspect-square">
                        {/* eslint-disable-next-line @next/next/no-img-element -- blob: preview URL from createObjectURL; next/image cannot optimize it */}
                        <img
                            src={item.previewUrl}
                            alt={`Training image ${index + 1}`}
                            className="h-full w-full rounded-lg object-cover"
                        />
                        <button
                            type="button"
                            onClick={(event) => {
                                event.stopPropagation();
                                onRemove(index);
                            }}
                            className="absolute -right-1 -top-1 rounded-full bg-red-500 p-1 opacity-0 transition group-hover:opacity-100"
                        >
                            <svg
                                className="h-3 w-3"
                                fill="none"
                                viewBox="0 0 24 24"
                                stroke="currentColor"
                            >
                                <path
                                    strokeLinecap="round"
                                    strokeLinejoin="round"
                                    strokeWidth={2}
                                    d="M6 18L18 6M6 6l12 12"
                                />
                            </svg>
                        </button>
                    </div>
                    <div className="mt-2 truncate text-xs text-white/50">{item.file.name}</div>
                    {showCaptions && (
                        <textarea
                            value={item.caption}
                            onChange={(event) => onCaptionChange(index, event.target.value)}
                            placeholder={captionPlaceholder}
                            rows={3}
                            className="mt-2 w-full rounded-lg border border-white/15 bg-white/5 px-3 py-2 text-sm text-white placeholder:text-white/40 outline-none focus:border-cyan-300/50"
                        />
                    )}
                </div>
            ))}
        </div>
    );
}

function ReadOnlyTrainingImagesGrid({ items }: { items: TrainingImage[] }) {
    return (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {items.map((item, index) => (
                <div
                    key={`${item.image_url}-${index}`}
                    className="rounded-lg border border-cyan-500/20 bg-slate-900/70 p-3"
                >
                    <div className="aspect-square overflow-hidden rounded-lg">
                        {/* eslint-disable-next-line @next/next/no-img-element -- read-only thumbnails of stored uploads; kept as <img> to avoid re-optimizing user images */}
                        <img
                            src={item.image_url}
                            alt={item.original_filename || `Original training image ${index + 1}`}
                            className="h-full w-full object-cover"
                        />
                    </div>
                    <div className="mt-2 truncate text-xs text-white/50">
                        {item.original_filename || `Original image ${index + 1}`}
                    </div>
                    <div className="mt-2 rounded-lg bg-black/20 px-3 py-2 text-sm text-white/80">
                        {item.caption?.trim() || "No caption stored"}
                    </div>
                </div>
            ))}
        </div>
    );
}

// ---- Page shell ----

export default function TrainPage() {
    const [activeTab, setActiveTab] = useState<TabType>("import");
    const [selectedRetrainModelId, setSelectedRetrainModelId] = useState<string | null>(null);

    const openRetrainTab = useCallback((modelId: string) => {
        setSelectedRetrainModelId(modelId);
        setActiveTab("retrain");
    }, []);

    return (
        <ProtectedRoute>
            <main className="min-h-screen w-full bg-slate-950/90 text-white">
                <NavLinkBar />

                <div className="mx-auto max-w-5xl px-4 pb-12 pt-24">
                    <h1 className="mb-6 text-2xl font-bold">Train Custom Models</h1>

                    <div className="mb-6 flex flex-wrap gap-2">
                        {(
                            [
                                { id: "import", label: "Import from HuggingFace" },
                                { id: "train", label: "Train New Model" },
                                { id: "retrain", label: "Retrain Model" },
                                { id: "jobs", label: "My Jobs" },
                            ] as { id: TabType; label: string }[]
                        ).map((tab) => (
                            <button
                                key={tab.id}
                                type="button"
                                onClick={() => setActiveTab(tab.id)}
                                className={`rounded-lg px-4 py-2 text-sm font-medium transition ${
                                    activeTab === tab.id
                                        ? "border border-cyan-300/40 bg-cyan-400/20 text-cyan-300"
                                        : "bg-white/10 text-white/70 hover:bg-white/15"
                                }`}
                            >
                                {tab.label}
                            </button>
                        ))}
                    </div>

                    {activeTab === "import" && <HuggingFaceImportForm />}
                    {activeTab === "train" && <TrainingForm />}
                    {activeTab === "retrain" && (
                        <RetrainForm
                            selectedModelId={selectedRetrainModelId}
                            onSelectModel={setSelectedRetrainModelId}
                        />
                    )}
                    {activeTab === "jobs" && <TrainingJobsList onRetrain={openRetrainTab} />}
                </div>
            </main>
        </ProtectedRoute>
    );
}

// ---- Tab: Import from HuggingFace ----

function HuggingFaceImportForm() {
    const [repoUrl, setRepoUrl] = useState("");
    const [validating, setValidating] = useState(false);
    const [validation, setValidation] = useState<HFValidationResult | null>(null);
    const [name, setName] = useState("");
    const [triggerWord, setTriggerWord] = useState("");
    const [modelType, setModelType] = useState<ModelType>("flux");
    const [importing, setImporting] = useState(false);
    const [error, setError] = useState<string | null>(null);
    const [success, setSuccess] = useState(false);

    const extractRepoId = (url: string): string => {
        const match = url.match(/huggingface\.co\/([^/]+\/[^/]+)/);
        return match ? match[1] : url.trim();
    };

    const handleValidate = async () => {
        const repoId = extractRepoId(repoUrl);
        if (!repoId || repoId.length < 3) {
            setError("Please enter a valid HuggingFace repository ID (e.g., user/model-name)");
            return;
        }

        setValidating(true);
        setError(null);
        setSuccess(false);
        setValidation(null);

        try {
            const result = await apiService.validateHuggingFace(repoId);
            setValidation(result);
            if (result.is_valid) {
                setName(result.suggested_name || repoId.split("/")[1] || "");
                setTriggerWord(result.suggested_trigger_word || "");
                if (result.model_type) {
                    setModelType(result.model_type);
                }
            }
        } catch (err) {
            setError(err instanceof Error ? err.message : "Validation failed");
        } finally {
            setValidating(false);
        }
    };

    const handleImport = async () => {
        const repoId = extractRepoId(repoUrl);
        if (!repoId || !name || !triggerWord) {
            return;
        }

        setImporting(true);
        setError(null);

        try {
            await apiService.importHuggingFace({
                repo_id: repoId,
                name,
                trigger_word: triggerWord,
                model_type: modelType,
            });
            setSuccess(true);
            setRepoUrl("");
            setValidation(null);
            setName("");
            setTriggerWord("");
        } catch (err) {
            setError(err instanceof Error ? err.message : "Import failed");
        } finally {
            setImporting(false);
        }
    };

    return (
        <div className="rounded-2xl border border-white/15 bg-white/5 p-6">
            <h2 className="mb-4 text-lg font-semibold">Import from HuggingFace</h2>

            {success && (
                <div className="mb-4 rounded-lg border border-green-500/40 bg-green-500/20 p-3 text-sm text-green-300">
                    Model imported successfully!
                </div>
            )}

            {error && (
                <div className="mb-4 rounded-lg border border-red-500/40 bg-red-500/20 p-3 text-sm text-red-300">
                    {error}
                </div>
            )}

            <div className="space-y-4">
                <div>
                    <label className="mb-1 block text-sm text-white/70">
                        HuggingFace Repository URL or ID
                    </label>
                    <div className="flex gap-2">
                        <input
                            type="text"
                            value={repoUrl}
                            onChange={(event) => setRepoUrl(event.target.value)}
                            placeholder="user/model-name or https://huggingface.co/user/model-name"
                            className="flex-1 rounded-lg border border-white/15 bg-white/5 px-3 py-2 text-white placeholder:text-white/40 outline-none focus:border-cyan-300/50"
                        />
                        <button
                            type="button"
                            onClick={handleValidate}
                            disabled={validating || !repoUrl.trim()}
                            className="rounded-lg bg-white/10 px-4 py-2 text-sm font-medium transition hover:bg-white/15 disabled:opacity-50"
                        >
                            {validating ? "Checking..." : "Validate"}
                        </button>
                    </div>
                </div>

                {validation?.is_valid && (
                    <>
                        <div className="rounded-lg border border-cyan-500/30 bg-cyan-500/10 p-3 text-sm">
                            <span className="text-cyan-300">Valid repository found!</span>
                            {validation.model_type && (
                                <span className="ml-2 text-white/70">
                                    Detected type: {validation.model_type.toUpperCase()}
                                </span>
                            )}
                        </div>

                        <div className="grid gap-4 md:grid-cols-2">
                            <div>
                                <label className="mb-1 block text-sm text-white/70">
                                    Model Name
                                </label>
                                <input
                                    type="text"
                                    value={name}
                                    onChange={(event) => setName(event.target.value)}
                                    className="w-full rounded-lg border border-white/15 bg-white/5 px-3 py-2 text-white outline-none focus:border-cyan-300/50"
                                />
                            </div>
                            <div>
                                <label className="mb-1 block text-sm text-white/70">
                                    Trigger Word
                                </label>
                                <input
                                    type="text"
                                    value={triggerWord}
                                    onChange={(event) => setTriggerWord(event.target.value)}
                                    className="w-full rounded-lg border border-white/15 bg-white/5 px-3 py-2 text-white outline-none focus:border-cyan-300/50"
                                />
                            </div>
                        </div>

                        <div>
                            <label className="mb-1 block text-sm text-white/70">Model Type</label>
                            <div className="flex gap-2">
                                {(["flux", "sdxl"] as const).map((type) => (
                                    <button
                                        key={type}
                                        type="button"
                                        onClick={() => setModelType(type)}
                                        className={`rounded-lg px-4 py-2 text-sm transition ${
                                            modelType === type
                                                ? "border border-cyan-300/40 bg-cyan-400/20"
                                                : "bg-white/10 hover:bg-white/15"
                                        }`}
                                    >
                                        {type.toUpperCase()}
                                    </button>
                                ))}
                            </div>
                        </div>

                        <button
                            type="button"
                            onClick={handleImport}
                            disabled={importing || !name || !triggerWord}
                            className="w-full rounded-lg bg-cyan-500/80 py-3 font-medium text-white transition hover:bg-cyan-500 disabled:opacity-50"
                        >
                            {importing ? "Importing..." : "Import Model"}
                        </button>
                    </>
                )}

                {validation && !validation.is_valid && (
                    <div className="rounded-lg border border-red-500/40 bg-red-500/20 p-3 text-sm text-red-300">
                        {validation.error_message || "Invalid repository"}
                    </div>
                )}
            </div>
        </div>
    );
}

// ---- Tab: Train New Model ----

function TrainingForm() {
    const [modelName, setModelName] = useState("");
    const [triggerWord, setTriggerWord] = useState("");
    const [modelType, setModelType] = useState<ModelType>("flux");
    const [captionMode, setCaptionMode] = useState<CaptionMode>("inline");
    const [captionsFile, setCaptionsFile] = useState<File | null>(null);
    const [uploading, setUploading] = useState(false);
    const [training, setTraining] = useState(false);
    const [error, setError] = useState<string | null>(null);
    const [success, setSuccess] = useState(false);
    const fileInputRef = useRef<HTMLInputElement>(null);
    const captionsFileInputRef = useRef<HTMLInputElement>(null);
    const {
        trainingItems,
        trainingItemsRef,
        replaceTrainingItems,
        clearTrainingItems,
        appendFiles,
        removeFile,
        updateCaption,
    } = useTrainingFileItems(MAX_TRAINING_IMAGES, setError);
    const { uploadMissingInlineTrainingItems } = useTrainingImageUploads({
        replaceTrainingItems,
    });

    const handleFileChange = (event: React.ChangeEvent<HTMLInputElement>) => {
        setError(null);
        setSuccess(false);
        appendFiles(Array.from(event.target.files || []));
        event.target.value = "";
    };

    const handleDrop = useCallback(
        (event: React.DragEvent) => {
            event.preventDefault();
            setError(null);
            setSuccess(false);
            appendFiles(Array.from(event.dataTransfer.files));
        },
        [appendFiles]
    );

    let submitLabel = "Start Training";
    if (uploading) {
        submitLabel = "Uploading images...";
    } else if (training) {
        submitLabel = "Starting training...";
    }

    const handleSubmit = async () => {
        const activeTrainingItems = trainingItemsRef.current;

        if (activeTrainingItems.length < MIN_TRAINING_IMAGES || !modelName || !triggerWord) {
            return;
        }

        if (captionMode === "inline" && activeTrainingItems.some((item) => !item.caption.trim())) {
            setError("Please add a caption for every training image.");
            return;
        }

        if (captionMode === "file" && !captionsFile) {
            setError("Please upload a caption CSV file.");
            return;
        }

        setUploading(true);
        setError(null);

        try {
            let trainingPairs: TrainingPairInput[];
            if (captionMode === "inline") {
                const uploadedItems = await uploadMissingInlineTrainingItems(activeTrainingItems);
                trainingPairs = buildInlineTrainingPairs(uploadedItems);
            } else {
                const uploadResult = await apiService.uploadTrainingImages(
                    activeTrainingItems.map((item) => item.file),
                    captionsFile
                );
                trainingPairs = buildManifestTrainingPairs(uploadResult.items);
            }

            setUploading(false);
            setTraining(true);

            await apiService.startTraining({
                model_name: modelName,
                trigger_word: triggerWord,
                model_type: modelType,
                training_pairs: trainingPairs,
            });

            setSuccess(true);
            clearTrainingItems();
            setModelName("");
            setTriggerWord("");
            setCaptionMode("inline");
            setCaptionsFile(null);
            if (fileInputRef.current) {
                fileInputRef.current.value = "";
            }
            if (captionsFileInputRef.current) {
                captionsFileInputRef.current.value = "";
            }
        } catch (err) {
            setError(err instanceof Error ? err.message : "Training failed to start");
        } finally {
            setUploading(false);
            setTraining(false);
        }
    };

    return (
        <div className="rounded-2xl border border-white/15 bg-white/5 p-6">
            <h2 className="mb-4 text-lg font-semibold">Train New Model</h2>

            {success && (
                <div className="mb-4 rounded-lg border border-green-500/40 bg-green-500/20 p-3 text-sm text-green-300">
                    Training job started! Check the My Jobs tab to monitor progress.
                </div>
            )}

            {error && (
                <div className="mb-4 rounded-lg border border-red-500/40 bg-red-500/20 p-3 text-sm text-red-300">
                    {error}
                </div>
            )}

            <div className="space-y-4">
                <div className="grid gap-4 md:grid-cols-2">
                    <div>
                        <label className="mb-1 block text-sm text-white/70">Model Name</label>
                        <input
                            type="text"
                            value={modelName}
                            onChange={(event) => setModelName(event.target.value)}
                            placeholder="my-custom-whale"
                            className="w-full rounded-lg border border-white/15 bg-white/5 px-3 py-2 text-white placeholder:text-white/40 outline-none focus:border-cyan-300/50"
                        />
                    </div>
                    <div>
                        <label className="mb-1 block text-sm text-white/70">Trigger Word</label>
                        <input
                            type="text"
                            value={triggerWord}
                            onChange={(event) => setTriggerWord(event.target.value)}
                            placeholder="MYWHALE"
                            className="w-full rounded-lg border border-white/15 bg-white/5 px-3 py-2 text-white placeholder:text-white/40 outline-none focus:border-cyan-300/50"
                        />
                    </div>
                </div>

                <div>
                    <label className="mb-1 block text-sm text-white/70">Model Type</label>
                    <div className="flex gap-2">
                        {(["flux", "sdxl"] as const).map((type) => (
                            <button
                                key={type}
                                type="button"
                                onClick={() => setModelType(type)}
                                className={`rounded-lg px-4 py-2 text-sm transition ${
                                    modelType === type
                                        ? "border border-cyan-300/40 bg-cyan-400/20"
                                        : "bg-white/10 hover:bg-white/15"
                                }`}
                            >
                                {type.toUpperCase()}
                                <span className="ml-2 text-xs text-white/50">
                                    {TRAINING_COST_LABEL[type]}
                                </span>
                            </button>
                        ))}
                    </div>
                </div>

                <div>
                    <label className="mb-1 block text-sm text-white/70">
                        Training Images ({trainingItems.length}/{MAX_TRAINING_IMAGES}, min{" "}
                        {MIN_TRAINING_IMAGES})
                    </label>

                    <div className="mb-3 space-y-1 rounded-lg border border-cyan-500/20 bg-cyan-500/5 p-3 text-sm text-white/70">
                        <p className="font-medium text-cyan-300">Upload requirements</p>
                        <ul className="list-disc space-y-0.5 pl-4 text-xs">
                            <li>
                                {MIN_TRAINING_IMAGES} to {MAX_TRAINING_IMAGES} images in JPG, PNG,
                                or WebP format
                            </li>
                            <li>Each image needs a caption describing its content</li>
                            <li>
                                Use <strong>Inline</strong> mode to type captions per image, or{" "}
                                <strong>Caption File</strong> to upload a CSV
                            </li>
                            <li>
                                CSV format: two columns named{" "}
                                <code className="rounded bg-white/10 px-1">filename</code> and{" "}
                                <code className="rounded bg-white/10 px-1">caption</code>
                            </li>
                            <li>
                                The <code className="rounded bg-white/10 px-1">filename</code>{" "}
                                column must match the exact name of each uploaded image file
                            </li>
                            <li>The same images and captions work for both Flux and SDXL models</li>
                        </ul>
                    </div>

                    <FileDropzone
                        fileInputRef={fileInputRef}
                        onChange={handleFileChange}
                        onDrop={handleDrop}
                        label="Drop images here or click to browse"
                        sublabel={`JPG, PNG, or WebP · ${MIN_TRAINING_IMAGES}-${MAX_TRAINING_IMAGES} high-quality images`}
                    />

                    {trainingItems.length > 0 && (
                        <div className="mt-4 space-y-4">
                            <div>
                                <label className="mb-2 block text-sm text-white/70">
                                    Caption Input Mode
                                </label>
                                <div className="flex gap-2">
                                    {(["inline", "file"] as const).map((mode) => (
                                        <button
                                            key={mode}
                                            type="button"
                                            onClick={() => {
                                                setCaptionMode(mode);
                                                if (mode === "inline") {
                                                    setCaptionsFile(null);
                                                    if (captionsFileInputRef.current) {
                                                        captionsFileInputRef.current.value = "";
                                                    }
                                                }
                                                setError(null);
                                                setSuccess(false);
                                            }}
                                            className={`rounded-lg px-4 py-2 text-sm transition ${
                                                captionMode === mode
                                                    ? "border border-cyan-300/40 bg-cyan-400/20"
                                                    : "bg-white/10 hover:bg-white/15"
                                            }`}
                                        >
                                            {mode === "inline" ? "Inline" : "Caption File"}
                                        </button>
                                    ))}
                                </div>
                            </div>

                            {captionMode === "inline" && (
                                <p className="rounded-lg border border-cyan-500/20 bg-cyan-500/5 px-3 py-2 text-xs text-cyan-100/80">
                                    Set a trigger word, then describe each image. Strong captions
                                    that include your trigger word lead to better LoRA results.
                                </p>
                            )}

                            {captionMode === "file" && (
                                <div>
                                    <label className="mb-1 block text-sm text-white/70">
                                        Caption CSV
                                    </label>
                                    <input
                                        ref={captionsFileInputRef}
                                        type="file"
                                        accept=".csv,text/csv"
                                        onChange={(event) => {
                                            setCaptionsFile(event.target.files?.[0] ?? null);
                                            setError(null);
                                            setSuccess(false);
                                        }}
                                        className="block w-full rounded-lg border border-white/15 bg-white/5 px-3 py-2 text-sm text-white file:mr-3 file:rounded-md file:border-0 file:bg-cyan-500/20 file:px-3 file:py-1.5 file:text-cyan-200"
                                    />
                                    <p className="mt-1 text-xs text-white/50">
                                        CSV with columns:{" "}
                                        <code className="rounded bg-white/10 px-1">filename</code>,{" "}
                                        <code className="rounded bg-white/10 px-1">caption</code>.
                                        Each row&apos;s filename must match an uploaded image
                                        exactly.
                                    </p>
                                </div>
                            )}

                            {captionMode === "inline" && (
                                <EditableTrainingItemsGrid
                                    items={trainingItems}
                                    onRemove={removeFile}
                                    onCaptionChange={updateCaption}
                                />
                            )}

                            {captionMode === "file" && (
                                <EditableTrainingItemsGrid
                                    items={trainingItems}
                                    onRemove={removeFile}
                                    onCaptionChange={updateCaption}
                                    showCaptions={false}
                                />
                            )}
                        </div>
                    )}
                </div>

                <div className="rounded-lg bg-white/5 p-3 text-sm text-white/70">
                    <strong>Estimated cost:</strong> {TRAINING_COST_LABEL[modelType]}
                </div>

                <button
                    type="button"
                    onClick={handleSubmit}
                    disabled={
                        uploading ||
                        training ||
                        trainingItems.length < MIN_TRAINING_IMAGES ||
                        !modelName ||
                        !triggerWord
                    }
                    className="w-full rounded-lg bg-cyan-500/80 py-3 font-medium text-white transition hover:bg-cyan-500 disabled:opacity-50"
                >
                    {submitLabel}
                </button>
            </div>
        </div>
    );
}

// ---- Tab: Retrain Model ----

interface RetrainFormProps {
    selectedModelId: string | null;
    onSelectModel: (modelId: string | null) => void;
}

function RetrainForm({ selectedModelId, onSelectModel }: RetrainFormProps) {
    const [models, setModels] = useState<LoraModel[]>([]);
    const [modelsLoading, setModelsLoading] = useState(true);
    const [loadingOriginalImages, setLoadingOriginalImages] = useState(false);
    const [originalImages, setOriginalImages] = useState<TrainingImage[]>([]);
    const [modelName, setModelName] = useState("");
    const [triggerWord, setTriggerWord] = useState("");
    const [uploading, setUploading] = useState(false);
    const [training, setTraining] = useState(false);
    const [error, setError] = useState<string | null>(null);
    const [success, setSuccess] = useState(false);
    const fileInputRef = useRef<HTMLInputElement>(null);

    const selectedModel = models.find((model) => model.id === selectedModelId) ?? null;
    const maxNewImages = Math.max(0, MAX_TRAINING_IMAGES - originalImages.length);
    const {
        trainingItems,
        trainingItemsRef,
        replaceTrainingItems,
        clearTrainingItems,
        appendFiles,
        removeFile,
        updateCaption,
    } = useTrainingFileItems(maxNewImages, setError);
    const { uploadMissingInlineTrainingItems } = useTrainingImageUploads({
        replaceTrainingItems,
    });

    const combinedImageCount = originalImages.length + trainingItems.length;
    const originalCaptionsMissing = originalImages.some((image) => !image.caption?.trim());

    useEffect(() => {
        let cancelled = false;

        const loadModels = async () => {
            setModelsLoading(true);
            try {
                const response = await apiService.listLoraModels();
                if (cancelled) {
                    return;
                }
                const retrainableModels = response.models.filter(
                    (model) => model.is_owner && model.source_type === "replicate_trained"
                );
                setModels(retrainableModels);
            } catch (err) {
                if (!cancelled) {
                    setError(err instanceof Error ? err.message : "Failed to load trained models");
                    setModels([]);
                }
            } finally {
                if (!cancelled) {
                    setModelsLoading(false);
                }
            }
        };

        loadModels();

        return () => {
            cancelled = true;
        };
    }, []);

    useEffect(() => {
        let cancelled = false;

        if (!selectedModel) {
            setOriginalImages([]);
            setModelName("");
            setTriggerWord("");
            setLoadingOriginalImages(false);
            clearTrainingItems();
            return;
        }

        setLoadingOriginalImages(true);
        setError(null);
        setSuccess(false);
        clearTrainingItems();
        setModelName(getSuggestedRetrainName(selectedModel));
        setTriggerWord(selectedModel.trigger_word || "");

        apiService
            .getTrainingImages(selectedModel.id)
            .then((response) => {
                if (!cancelled) {
                    setOriginalImages(response.items);
                }
            })
            .catch((err: unknown) => {
                if (!cancelled) {
                    setOriginalImages([]);
                    setError(
                        err instanceof Error
                            ? err.message
                            : "Failed to load original training images"
                    );
                }
            })
            .finally(() => {
                if (!cancelled) {
                    setLoadingOriginalImages(false);
                }
            });

        return () => {
            cancelled = true;
        };
    }, [selectedModel, clearTrainingItems]);

    const handleFileChange = (event: React.ChangeEvent<HTMLInputElement>) => {
        setError(null);
        setSuccess(false);
        appendFiles(Array.from(event.target.files || []));
        event.target.value = "";
    };

    const handleDrop = useCallback(
        (event: React.DragEvent) => {
            event.preventDefault();
            setError(null);
            setSuccess(false);
            appendFiles(Array.from(event.dataTransfer.files));
        },
        [appendFiles]
    );

    let submitLabel = "Start Retraining";
    if (uploading) {
        submitLabel = "Uploading new images...";
    } else if (training) {
        submitLabel = "Starting retraining...";
    }

    const handleSubmit = async () => {
        const activeTrainingItems = trainingItemsRef.current;

        if (!selectedModel || !modelName || !triggerWord) {
            return;
        }

        if (activeTrainingItems.length === 0) {
            setError("Please add at least one new image for retraining.");
            return;
        }

        if (combinedImageCount < MIN_TRAINING_IMAGES || combinedImageCount > MAX_TRAINING_IMAGES) {
            setError(
                `The combined dataset must contain between ${MIN_TRAINING_IMAGES} and ${MAX_TRAINING_IMAGES} images.`
            );
            return;
        }

        if (originalCaptionsMissing) {
            setError(
                "This model has missing original captions, so it cannot be retrained from the stored dataset."
            );
            return;
        }

        if (activeTrainingItems.some((item) => !item.caption.trim())) {
            setError("Please add a caption for every new training image.");
            return;
        }

        setUploading(true);
        setError(null);

        try {
            const originalPairs = originalImages.map((item) => ({
                image_url: item.image_url,
                caption: item.caption?.trim() || "",
                original_filename: item.original_filename ?? null,
            }));
            const uploadedItems = await uploadMissingInlineTrainingItems(activeTrainingItems);
            const newPairs = buildInlineTrainingPairs(uploadedItems);

            setUploading(false);
            setTraining(true);

            await apiService.startTraining({
                model_name: modelName,
                trigger_word: triggerWord,
                model_type: selectedModel.model_type,
                training_pairs: [...originalPairs, ...newPairs],
                parent_lora_model_id: selectedModel.id,
            });

            setSuccess(true);
            clearTrainingItems();
            setModelName(getSuggestedRetrainName(selectedModel));
            setTriggerWord(selectedModel.trigger_word || "");
        } catch (err) {
            setError(err instanceof Error ? err.message : "Retraining failed to start");
        } finally {
            setUploading(false);
            setTraining(false);
        }
    };

    return (
        <div className="rounded-2xl border border-white/15 bg-white/5 p-6">
            <h2 className="mb-4 text-lg font-semibold">Retrain Existing Model</h2>

            {success && (
                <div className="mb-4 rounded-lg border border-green-500/40 bg-green-500/20 p-3 text-sm text-green-300">
                    Retraining job started! The original model is unchanged; the new run will create
                    a fresh version.
                </div>
            )}

            {error && (
                <div className="mb-4 rounded-lg border border-red-500/40 bg-red-500/20 p-3 text-sm text-red-300">
                    {error}
                </div>
            )}

            <div className="space-y-5">
                <div>
                    <label className="mb-1 block text-sm text-white/70">Base Model</label>
                    <select
                        value={selectedModelId ?? ""}
                        onChange={(event) => onSelectModel(event.target.value || null)}
                        disabled={modelsLoading}
                        className="w-full rounded-lg border border-white/15 bg-white/5 px-3 py-2 text-white outline-none focus:border-cyan-300/50 disabled:opacity-60"
                    >
                        <option value="">Select one of your trained models</option>
                        {models.map((model) => (
                            <option key={model.id} value={model.id}>
                                {model.name} · v{model.version ?? 1} ·{" "}
                                {model.model_type.toUpperCase()}
                            </option>
                        ))}
                    </select>
                    <p className="mt-1 text-xs text-white/50">
                        Only your Replicate-trained models are eligible for retraining.
                    </p>
                </div>

                {selectedModel && (
                    <>
                        <div className="grid gap-4 md:grid-cols-2">
                            <div>
                                <label className="mb-1 block text-sm text-white/70">
                                    New Model Name
                                </label>
                                <input
                                    type="text"
                                    value={modelName}
                                    onChange={(event) => setModelName(event.target.value)}
                                    className="w-full rounded-lg border border-white/15 bg-white/5 px-3 py-2 text-white outline-none focus:border-cyan-300/50"
                                />
                            </div>
                            <div>
                                <label className="mb-1 block text-sm text-white/70">
                                    Trigger Word
                                </label>
                                <input
                                    type="text"
                                    value={triggerWord}
                                    onChange={(event) => setTriggerWord(event.target.value)}
                                    className="w-full rounded-lg border border-white/15 bg-white/5 px-3 py-2 text-white outline-none focus:border-cyan-300/50"
                                />
                            </div>
                        </div>

                        <div className="rounded-lg border border-cyan-500/20 bg-cyan-500/5 p-3 text-sm text-white/70">
                            <div className="font-medium text-cyan-300">Retrain configuration</div>
                            <div className="mt-1">
                                Base model type: {selectedModel.model_type.toUpperCase()}
                            </div>
                            <div className="mt-1">
                                Current version: v{selectedModel.version ?? 1}
                            </div>
                            <div className="mt-1">
                                Combined dataset size: {combinedImageCount}/{MAX_TRAINING_IMAGES}{" "}
                                images
                            </div>
                        </div>

                        <div>
                            <div className="mb-2 flex items-center justify-between">
                                <label className="block text-sm text-white/70">
                                    Original Training Images ({originalImages.length})
                                </label>
                                {loadingOriginalImages && (
                                    <span className="text-xs text-white/50">Loading...</span>
                                )}
                            </div>
                            <div className="mb-3 rounded-lg border border-white/10 bg-slate-900/40 p-3 text-sm text-white/60">
                                These images are read-only. Retraining creates a fresh run from the
                                original dataset plus the new images you add below.
                            </div>
                            {!loadingOriginalImages && originalImages.length > 0 && (
                                <ReadOnlyTrainingImagesGrid items={originalImages} />
                            )}
                        </div>

                        <div>
                            <label className="mb-1 block text-sm text-white/70">
                                Additional Images ({trainingItems.length}/{maxNewImages || 0})
                            </label>
                            <div className="mb-3 rounded-lg border border-cyan-500/20 bg-cyan-500/5 p-3 text-sm text-white/70">
                                Add at least one new image. The final combined dataset must stay
                                within the current {MIN_TRAINING_IMAGES}-{MAX_TRAINING_IMAGES} image
                                training limit.
                            </div>
                            {trainingItems.length > 0 && (
                                <p className="mb-3 rounded-lg border border-cyan-500/20 bg-cyan-500/5 px-3 py-2 text-xs text-cyan-100/80">
                                    Write a caption for each new image. Original images stay
                                    read-only.
                                </p>
                            )}

                            <FileDropzone
                                fileInputRef={fileInputRef}
                                onChange={handleFileChange}
                                onDrop={handleDrop}
                                disabled={loadingOriginalImages || maxNewImages === 0}
                                label={
                                    maxNewImages === 0
                                        ? `This model already uses the current ${MAX_TRAINING_IMAGES}-image limit`
                                        : "Drop new images here or click to browse"
                                }
                                sublabel={
                                    maxNewImages === 0
                                        ? "Choose a parent model with fewer original images to add more data"
                                        : `JPG, PNG, or WebP · you can add up to ${maxNewImages} more image${maxNewImages === 1 ? "" : "s"}`
                                }
                            />

                            {trainingItems.length > 0 && (
                                <div className="mt-4">
                                    <EditableTrainingItemsGrid
                                        items={trainingItems}
                                        onRemove={removeFile}
                                        onCaptionChange={updateCaption}
                                        captionPlaceholder="Describe this new image for retraining"
                                    />
                                </div>
                            )}
                        </div>

                        <button
                            type="button"
                            onClick={handleSubmit}
                            disabled={
                                uploading ||
                                training ||
                                !selectedModel ||
                                !modelName ||
                                !triggerWord ||
                                trainingItems.length === 0 ||
                                combinedImageCount < MIN_TRAINING_IMAGES ||
                                combinedImageCount > MAX_TRAINING_IMAGES ||
                                originalCaptionsMissing
                            }
                            className="w-full rounded-lg bg-cyan-500/80 py-3 font-medium text-white transition hover:bg-cyan-500 disabled:opacity-50"
                        >
                            {submitLabel}
                        </button>
                    </>
                )}

                {!modelsLoading && models.length === 0 && (
                    <div className="rounded-lg border border-white/10 bg-white/5 p-4 text-sm text-white/60">
                        No retrainable models found yet. Train a model first, then come back here to
                        create a new version.
                    </div>
                )}
            </div>
        </div>
    );
}

// ---- Tab: My Jobs ----

// Progress is only meaningful while Replicate is actually running the job.
function isJobInProgress(job: TrainingJob): boolean {
    return job.progress != null && ["queued", "processing"].includes(job.status);
}

function formatRelativeTime(dateString: string): string {
    const diffSeconds = Math.floor((Date.now() - new Date(dateString).getTime()) / 1000);
    if (diffSeconds < 60) return "just now";
    const diffMinutes = Math.floor(diffSeconds / 60);
    if (diffMinutes < 60) return `${diffMinutes}m ago`;
    const diffHours = Math.floor(diffMinutes / 60);
    if (diffHours < 24) return `${diffHours}h ago`;
    const diffDays = Math.floor(diffHours / 24);
    if (diffDays < 7) return `${diffDays}d ago`;
    return new Date(dateString).toLocaleDateString();
}

const JOBS_ERROR_CLASSES =
    "mb-4 rounded-lg border border-red-500/40 bg-red-500/20 p-3 text-sm text-red-300";

function TrainingJobsList({ onRetrain }: { onRetrain: (modelId: string) => void }) {
    const [jobs, setJobs] = useState<TrainingJob[]>([]);
    const [loading, setLoading] = useState(true);
    const [loadError, setLoadError] = useState<string | null>(null);
    // Kept apart from loadError: fetchJobs runs on every SSE event and poll tick, and
    // a successful refresh must not wipe a cancel failure before the user reads it.
    const [cancelError, setCancelError] = useState<string | null>(null);

    const fetchJobs = useCallback(async () => {
        try {
            const { jobs: fetchedJobs } = await apiService.listTrainingJobs();
            setJobs(fetchedJobs);
            setLoadError(null);
        } catch (err) {
            setLoadError(err instanceof Error ? err.message : "Failed to load training jobs");
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => {
        fetchJobs();
    }, [fetchJobs]);

    const { connected } = useTrainingSSE(jobs, setJobs, fetchJobs);

    const handleCancel = async (jobId: string) => {
        try {
            await apiService.cancelTraining(jobId);
            setCancelError(null);
            fetchJobs();
        } catch (err) {
            setCancelError(err instanceof Error ? err.message : "Failed to cancel training job");
        }
    };

    return (
        <div className="rounded-2xl border border-white/15 bg-white/5 p-6">
            <div className="mb-4 flex items-center justify-between">
                <h2 className="text-lg font-semibold">Training Jobs</h2>
                {connected && (
                    <span className="inline-flex items-center gap-1 text-xs text-green-400">
                        <span className="relative flex h-1.5 w-1.5">
                            <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-green-400 opacity-75" />
                            <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-green-400" />
                        </span>
                        Live
                    </span>
                )}
            </div>

            {loadError && <div className={JOBS_ERROR_CLASSES}>{loadError}</div>}
            {cancelError && <div className={JOBS_ERROR_CLASSES}>{cancelError}</div>}

            {loading && <p className="text-white/50">Loading...</p>}

            {!loading && jobs.length === 0 && (
                <p className="text-white/50">No training jobs yet. Start training a model!</p>
            )}

            {!loading && jobs.length > 0 && (
                <div className="space-y-3">
                    {jobs.map((job) => (
                        <div
                            key={job.id}
                            className="rounded-lg border border-white/10 bg-white/5 p-4"
                        >
                            <div className="flex items-start justify-between gap-4">
                                <div>
                                    <div className="flex items-center gap-2">
                                        <span className="font-medium">{job.model_name}</span>
                                        <StatusBadge status={job.status} />
                                        <span
                                            className={`rounded px-1.5 py-0.5 text-[10px] uppercase ${
                                                job.model_type === "flux"
                                                    ? "bg-purple-500/30 text-purple-200"
                                                    : "bg-blue-500/30 text-blue-200"
                                            }`}
                                        >
                                            {job.model_type}
                                        </span>
                                    </div>
                                    <div className="mt-1 text-sm text-white/50">
                                        Trigger: {job.trigger_word}
                                    </div>
                                    {job.parent_lora_model_id && (
                                        <div className="mt-1 text-xs text-cyan-200/80">
                                            Retraining from model ID:{" "}
                                            <span className="font-mono text-[11px]">
                                                {job.parent_lora_model_id}
                                            </span>
                                        </div>
                                    )}
                                    <div className="mt-1 text-xs text-white/40">
                                        Created {formatRelativeTime(job.created_at)}
                                        {job.completed_at && (
                                            <span className="ml-3">
                                                Completed {formatRelativeTime(job.completed_at)}
                                            </span>
                                        )}
                                    </div>
                                    {isJobInProgress(job) && (
                                        <div className="mt-1 text-xs text-cyan-200/80">
                                            Progress: {Math.round(job.progress ?? 0)}%
                                        </div>
                                    )}
                                    {job.error_message && (
                                        <div className="mt-2 text-sm text-red-400">
                                            Error: {job.error_message}
                                        </div>
                                    )}
                                </div>

                                <div className="flex shrink-0 gap-2">
                                    {["pending", "queued", "processing"].includes(job.status) && (
                                        <button
                                            type="button"
                                            onClick={() => handleCancel(job.id)}
                                            className="rounded-lg bg-red-500/20 px-3 py-1 text-sm text-red-300 transition hover:bg-red-500/30"
                                        >
                                            Cancel
                                        </button>
                                    )}
                                    {job.status === "succeeded" && job.output_model_id && (
                                        <button
                                            type="button"
                                            onClick={() => onRetrain(job.output_model_id!)}
                                            className="rounded-lg bg-cyan-500/20 px-3 py-1 text-sm text-cyan-200 transition hover:bg-cyan-500/30"
                                        >
                                            Retrain
                                        </button>
                                    )}
                                </div>
                            </div>
                        </div>
                    ))}
                </div>
            )}
        </div>
    );
}
