"use client";

// Selectable species tile (icon from /public/species-icons, common and scientific
// name) used by SpeciesList on the generate tool.

import Image from "next/image";

import type { Species } from "@/data/species";

type SpeciesCardProps = {
    species: Species;
    active: boolean;
    onClick: () => void;
};

export default function SpeciesCard({ species, active, onClick }: SpeciesCardProps) {
    const iconSrc = `/species-icons/${species.id}.jpg`;
    const containerClasses = active
        ? "border-cyan-200 bg-[#0f3a53]/90"
        : "border-white/70 bg-[#0f3a53]/90 hover:border-white hover:bg-[#0f3a53]/80";

    return (
        <button
            type="button"
            onClick={onClick}
            className={`w-full rounded-xl border-2 text-left shadow-sm transition ${containerClasses}`}
            title={species.sci}
        >
            <div className="flex items-center gap-3 p-3">
                <div className="relative h-[72px] w-[72px] shrink-0">
                    <Image
                        src={iconSrc}
                        alt={`${species.common} line drawing`}
                        fill
                        sizes="72px"
                        className="object-contain"
                    />
                </div>

                <div className="leading-tight">
                    <div className="text-base font-semibold text-white">{species.common}</div>
                    <div className="text-xs italic text-white/80">{species.sci}</div>
                </div>
            </div>
        </button>
    );
}
