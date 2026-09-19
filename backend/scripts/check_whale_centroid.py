"""Print basic statistics for backend/whale_species_centroid.pt.

That file is the CLIP centroid consumed by app/services/clip_service.py (see
scripts/create_whale_centroid.py for how it is produced). The path is resolved
relative to this script, so it works from any working directory:

    python scripts/check_whale_centroid.py
"""

from pathlib import Path

import torch

CENTROID_PATH = Path(__file__).resolve().parent.parent / "whale_species_centroid.pt"


def main():
    # The file holds a single tensor, so restrict unpickling to tensors.
    centroid = torch.load(CENTROID_PATH, map_location="cpu", weights_only=True)
    print(f"File: {CENTROID_PATH}")
    print(f"Shape: {centroid.shape}")
    print(f"Data type: {centroid.dtype}")
    print(f"Device: {centroid.device}")
    print(f"Min value: {centroid.min().item()}")
    print(f"Max value: {centroid.max().item()}")
    print(f"Mean value: {centroid.mean().item()}")

    # Show first few values
    print(f"\nFirst 10 values: {centroid[0, :10]}")


if __name__ == "__main__":
    main()
