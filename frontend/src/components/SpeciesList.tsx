"use client";

// Single-column list of SpeciesCard tiles with one selectable entry.

import SpeciesCard from "./SpeciesCard";
import type { Species } from "@/data/species";

type SpeciesListProps = {
    species: Species[];
    selectedId?: string;
    onSelect: (id: string) => void;
    className?: string;
};

export default function SpeciesList({
    species,
    selectedId,
    onSelect,
    className,
}: SpeciesListProps) {
    return (
        <div className={`grid grid-cols-1 gap-2 ${className ?? ""}`}>
            {species.map((entry) => (
                <SpeciesCard
                    key={entry.id}
                    species={entry}
                    active={selectedId === entry.id}
                    onClick={() => onSelect(entry.id)}
                />
            ))}
        </div>
    );
}
