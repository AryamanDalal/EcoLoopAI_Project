"use client";

// Community rating gallery. Loads the rating queue per species (images whose
// moderation status is in RATING_QUEUE_STATUSES), overlays the viewer's saved
// ratings, and submits new 1-5 star ratings optimistically: the star is shown
// immediately and rolled back if the request fails. Species filter chips fetch
// only the selected species; with none selected every species is queried.

import { useEffect, useState } from "react";
import Image from "next/image";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { NavLinkBar } from "@/components/organisms/NavLinkBar";
import Stars from "@/components/molecules/Stars";
import TagChip from "@/components/molecules/TagChip";
import { apiService, ApiError, type ImagesListForModelOverviewResponse } from "@/lib/api";
import { SPECIES } from "@/data/species";

type RatedImage = {
    id: string;
    url: string;
    speciesName: string;
    userRating?: number;
};

const RATING_QUEUE_STATUSES = ["clip_passed", "in_rating", "approved"];
const IMAGES_PER_SPECIES = 12;

type ImageCardProps = {
    image: RatedImage;
    isSaving: boolean;
    onRate: (image: RatedImage, stars: number) => void;
};

function ImageCard({ image, isSaving, onRate }: ImageCardProps) {
    const [hoverRating, setHoverRating] = useState<number | null>(null);
    const displayRating = hoverRating ?? image.userRating ?? 0;
    let ratingLabel = "Tap to rate";

    if (isSaving) {
        ratingLabel = "Saving...";
    } else if (displayRating > 0) {
        ratingLabel = `${displayRating}/5`;
    }

    return (
        <div className="group relative aspect-[4/5] overflow-hidden rounded-2xl bg-slate-900/50 ring-1 ring-white/5 shadow-lg shadow-black/40">
            <Image
                src={image.url}
                alt={image.speciesName}
                fill
                sizes="(min-width: 1280px) 300px, (min-width: 768px) 240px, 50vw"
                className="object-cover transition-transform duration-500 group-hover:scale-105"
            />
            {/* group-focus-within keeps the star buttons visible while a keyboard user tabs through them. */}
            <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-black/80 via-black/30 to-transparent opacity-0 transition-opacity duration-300 group-hover:opacity-100 group-focus-within:opacity-100" />
            <div className="absolute inset-0 flex flex-col justify-between p-3 opacity-0 transition-opacity duration-300 group-hover:opacity-100 group-focus-within:opacity-100">
                <div className="flex justify-center">
                    <TagChip>{image.speciesName}</TagChip>
                </div>
                <div className="flex flex-col gap-2">
                    <div className="flex flex-col items-center gap-1">
                        <span className="text-xs font-medium text-white/70">Rate this image</span>
                        <div className="relative inline-flex items-center gap-2">
                            <Stars rating={displayRating} />
                            <div className="absolute inset-y-0 left-0 right-0 flex">
                                {[1, 2, 3, 4, 5].map((stars) => (
                                    <button
                                        key={stars}
                                        type="button"
                                        className={`flex-1 ${isSaving ? "cursor-wait" : ""}`}
                                        disabled={isSaving}
                                        onMouseEnter={() => {
                                            if (!isSaving) {
                                                setHoverRating(stars);
                                            }
                                        }}
                                        onMouseLeave={() => {
                                            if (!isSaving) {
                                                setHoverRating(null);
                                            }
                                        }}
                                        onClick={() => {
                                            if (!isSaving) {
                                                onRate(image, stars);
                                            }
                                        }}
                                        aria-label={`${stars} star${stars > 1 ? "s" : ""}`}
                                        aria-disabled={isSaving}
                                    />
                                ))}
                            </div>
                        </div>
                        <span className="text-xs font-semibold text-cyan-300">{ratingLabel}</span>
                    </div>
                </div>
            </div>
        </div>
    );
}

export default function RatingGalleryPage() {
    const [images, setImages] = useState<RatedImage[]>([]);
    const [activeSpeciesIds, setActiveSpeciesIds] = useState<string[]>([]);
    const [pendingRatings, setPendingRatings] = useState<Record<string, boolean>>({});
    const [loading, setLoading] = useState(false);
    const [errorMessage, setErrorMessage] = useState<string | null>(null);

    useEffect(() => {
        let isCurrent = true;

        async function loadImages() {
            setLoading(true);
            setErrorMessage(null);
            const speciesList =
                activeSpeciesIds.length > 0
                    ? SPECIES.filter((s) => activeSpeciesIds.includes(s.id))
                    : SPECIES;

            try {
                const results = await Promise.all(
                    speciesList.map(async (species) => {
                        try {
                            const data: ImagesListForModelOverviewResponse =
                                await apiService.getImagesBySpecies(
                                    species.common,
                                    IMAGES_PER_SPECIES,
                                    { statuses: RATING_QUEUE_STATUSES }
                                );

                            return {
                                images: data.images.map(
                                    (img): RatedImage => ({
                                        id: img.id,
                                        url: img.url,
                                        speciesName: species.common,
                                    })
                                ),
                                error: null as string | null,
                            };
                        } catch (error) {
                            let detail = `${species.common}: request failed`;
                            if (error instanceof ApiError && error.requestId) {
                                detail = `${species.common}: ${error.message} (request ID: ${error.requestId})`;
                            } else if (error instanceof Error) {
                                detail = `${species.common}: ${error.message}`;
                            }

                            return {
                                images: [] as RatedImage[],
                                error: detail,
                            };
                        }
                    })
                );

                if (!isCurrent) {
                    return;
                }

                const next = results.flatMap((result) => result.images);
                const errors = results.flatMap((result) => (result.error ? [result.error] : []));

                if (next.length === 0) {
                    setImages([]);
                    if (errors.length > 0) {
                        setErrorMessage(
                            `Unable to load the rating queue from the backend. ${errors[0]}`
                        );
                    }
                } else {
                    let userRatings: Record<string, number> = {};
                    try {
                        const ratingsData = await apiService.getUserRatings(
                            next.map((img) => img.id)
                        );
                        userRatings = ratingsData.ratings;
                    } catch {
                        // Non-critical: images still display, just without saved ratings.
                    }

                    const withRatings = next.map((img) => ({
                        ...img,
                        userRating: userRatings[img.id] ?? undefined,
                    }));

                    setImages(withRatings);
                    if (errors.length > 0) {
                        setErrorMessage(
                            `Loaded a partial rating queue. Some species failed to load. ${errors[0]}`
                        );
                    }
                }
            } catch (error) {
                if (!isCurrent) {
                    return;
                }

                setImages([]);
                setErrorMessage(
                    error instanceof ApiError && error.requestId
                        ? `Unable to load images from the backend. ${error.message} (request ID: ${error.requestId})`
                        : "Unable to load images from the backend."
                );
            } finally {
                if (isCurrent) {
                    setLoading(false);
                }
            }
        }

        void loadImages();

        return () => {
            isCurrent = false;
        };
    }, [activeSpeciesIds]);

    const handleToggleSpecies = (id: string) => {
        setActiveSpeciesIds((prev) =>
            prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
        );
    };

    const handleRate = async (image: RatedImage, stars: number) => {
        if (pendingRatings[image.id]) {
            return;
        }

        const previousRating = image.userRating;

        setErrorMessage(null);
        setImages((prev) =>
            prev.map((img) => {
                if (img.id !== image.id) {
                    return img;
                }

                return {
                    ...img,
                    userRating: stars,
                };
            })
        );

        setPendingRatings((prev) => ({
            ...prev,
            [image.id]: true,
        }));

        try {
            const response = await apiService.submitRating({
                image_id: image.id,
                rating_value: stars,
            });

            setImages((prev) =>
                prev.map((img) => {
                    if (img.id !== image.id) {
                        return img;
                    }

                    return {
                        ...img,
                        userRating: response.rating_value,
                    };
                })
            );
        } catch (error) {
            setImages((prev) =>
                prev.map((img) => {
                    if (img.id !== image.id) {
                        return img;
                    }

                    return {
                        ...img,
                        userRating: previousRating,
                    };
                })
            );

            if (error instanceof ApiError && error.status === 401) {
                setErrorMessage("Your session is no longer valid. Log in again and retry.");
            } else {
                setErrorMessage(
                    error instanceof ApiError && error.requestId
                        ? `Failed to save rating. Your selection was not saved. Request ID: ${error.requestId}`
                        : "Failed to save rating. Your selection was not saved."
                );
            }
        } finally {
            setPendingRatings((prev) => {
                const next = { ...prev };
                delete next[image.id];
                return next;
            });
        }
    };

    return (
        <ProtectedRoute>
            <div
                className="min-h-screen text-white"
                style={{
                    background: "linear-gradient(to bottom, var(--ocean-start), var(--ocean-end))",
                }}
            >
                <NavLinkBar />
                <main className="mx-auto flex max-w-6xl flex-col items-center gap-4 px-4 pb-16 pt-16 text-center md:px-8">
                    <section className="flex flex-col items-center gap-4 animate-fade">
                        <h1 className="splash-text">Help us improve!</h1>
                        <p className="accent-text">
                            Rate some of our images from 1 to 5 stars! Your feedback helps us
                            determine where thresholds are and which images need improvement.
                        </p>
                        <div className="divider" />
                        {loading && (
                            <p className="text-xs font-medium text-[rgba(var(--color-muted-rgb),0.9)]">
                                Resurfacing images...
                            </p>
                        )}
                        {errorMessage && (
                            <p className="max-w-md rounded-md bg-red-500/10 px-3 py-2 text-xs font-medium text-red-300 ring-1 ring-red-500/40 md:text-sm">
                                {errorMessage}
                            </p>
                        )}
                    </section>
                    <section className="flex w-full flex-col items-center gap-4">
                        <div className="flex flex-wrap justify-center gap-2">
                            {SPECIES.map((species) => {
                                const isActive = activeSpeciesIds.includes(species.id);
                                return (
                                    <button
                                        key={species.id}
                                        type="button"
                                        onClick={() => handleToggleSpecies(species.id)}
                                        aria-pressed={isActive}
                                        className="rounded-full focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-300"
                                    >
                                        <span
                                            className={
                                                "inline-flex items-center rounded-full border px-3 py-1 text-xs font-medium transition " +
                                                (isActive
                                                    ? "border-[var(--stroke)] bg-[rgba(var(--color-secondary-rgb),0.15)] text-cyan-200 shadow-lg shadow-cyan-500/20"
                                                    : "border-white/15 bg-white/5 text-white/80 hover:border-[var(--stroke)] hover:bg-[rgba(var(--color-secondary-rgb),0.1)] hover:text-cyan-100")
                                            }
                                        >
                                            {species.common}
                                        </span>
                                    </button>
                                );
                            })}
                        </div>
                        <div className="frame-edge w-full rounded-3xl border border-white/10 bg-black/25 p-3 shadow-[0_18px_60px_rgba(0,0,0,0.65)] backdrop-blur animate-fade">
                            {images.length === 0 && !loading && (
                                <div className="flex min-h-[200px] items-center justify-center text-sm text-white/60">
                                    No images are available yet.
                                </div>
                            )}
                            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
                                {images.map((image) => (
                                    <ImageCard
                                        key={image.id}
                                        image={image}
                                        isSaving={!!pendingRatings[image.id]}
                                        onRate={handleRate}
                                    />
                                ))}
                            </div>
                        </div>
                    </section>
                </main>
            </div>
        </ProtectedRoute>
    );
}
