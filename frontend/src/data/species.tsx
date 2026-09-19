// Canonical list of whale species a user can select in the generate, upload and
// rating tools. `common` is sent to the backend as `species_name` and must match
// the `common_name` column seeded by backend/supabase/seed.sql exactly.
// `group` drives the toothed/baleen columns of the species picker.
//
// The decorative silhouettes and facts used by the loader animations live in
// src/lib/whaleData.ts and are intentionally a separate, larger set.

export type SpeciesGroup = "toothed" | "baleen";

export type Species = {
    id: string;
    common: string;
    sci: string;
    group: SpeciesGroup;
};

export const SPECIES: Species[] = [
    {
        id: "humpback",
        common: "Humpback Whale",
        sci: "Megaptera novaeangliae",
        group: "baleen",
    },
    {
        id: "blue",
        common: "Blue Whale",
        sci: "Balaenoptera musculus",
        group: "baleen",
    },
    {
        id: "orca",
        common: "Orca",
        sci: "Orcinus orca",
        group: "toothed",
    },
    {
        id: "beluga",
        common: "Beluga Whale",
        sci: "Delphinapterus leucas",
        group: "toothed",
    },
    {
        id: "gray",
        common: "Gray Whale",
        sci: "Eschrichtius robustus",
        group: "baleen",
    },
    {
        id: "sperm",
        common: "Sperm Whale",
        sci: "Physeter macrocephalus",
        group: "toothed",
    },
];
