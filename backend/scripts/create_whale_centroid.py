"""Build backend/whale_species_centroid.pt from a folder of reference photos.

WHAT THE CENTROID IS
The app screens every uploaded or generated image with CLIP
(app/services/clip_service.py): it embeds the image with CLIP ViT-B/32
(openai/clip-vit-base-patch32), L2-normalises it and takes the cosine
similarity against a single reference vector. That reference is the centroid
stored in whale_species_centroid.pt: a 1x512 float tensor equal to the mean of
the L2-normalised CLIP image embeddings of a set of real whale photographs.
Images whose similarity falls below the service's threshold are marked
clip_failed instead of entering human rating.

HOW THE COMMITTED FILE WAS PRODUCED
The whale_species_centroid.pt checked into backend/ was generated with this
script over a private folder of drone/aerial humpback whale photographs (the
reference set is not part of the repository). Regenerate it with your own
reference images if your target species or imagery differs:

    python scripts/create_whale_centroid.py /path/to/reference/images
    python scripts/create_whale_centroid.py /path/to/images --output /tmp/c.pt

Only .jpg/.jpeg/.png files are used. The model downloads (~600 MB) on first
run; use --device to force cpu/mps/cuda.
"""

import argparse
from pathlib import Path

import torch
from PIL import Image
from transformers import CLIPProcessor, CLIPModel

CLIP_MODEL_ID = "openai/clip-vit-base-patch32"
SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png"}
DEFAULT_OUTPUT = Path(__file__).resolve().parent.parent / "whale_species_centroid.pt"


def load_images_from_folder(folder_path: Path) -> tuple[list[Image.Image], list[str]]:
    """Load all supported images from a folder as RGB PIL images."""
    images = []
    filenames = []

    for path in sorted(folder_path.iterdir()):
        if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue

        try:
            images.append(Image.open(path).convert("RGB"))
            filenames.append(path.name)
        except Exception as e:
            print(f"Skipping {path.name}: {e}")

    print(f"Loaded {len(images)} images from {folder_path}")
    return images, filenames


def compute_clip_embeddings(model, processor, device, images):
    """Return L2-normalised CLIP image embeddings for a list of PIL images."""
    with torch.no_grad():
        inputs = processor(images=images, return_tensors="pt", padding=True).to(device)
        image_features = model.get_image_features(**inputs)
        image_features /= image_features.norm(dim=-1, keepdim=True)
    return image_features


def compute_species_centroid(model, processor, device, species_folder: Path):
    """Compute the centroid (mean embedding) of all images in a folder."""
    images, _ = load_images_from_folder(species_folder)
    if not images:
        raise ValueError(f"No valid images found in {species_folder}")

    embeddings = compute_clip_embeddings(model, processor, device, images)
    centroid = embeddings.mean(dim=0, keepdim=True)

    print(f"Computed centroid from {len(images)} images")
    print(f"Centroid shape: {centroid.shape}")

    return centroid


def save_centroid(centroid, output_path: Path):
    """Save the centroid tensor (on CPU) to a .pt file."""
    torch.save(centroid.cpu(), output_path)
    print(f"Centroid saved to {output_path}")


def _default_device() -> str:
    if torch.cuda.is_available():
        return "cuda"
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "images_dir", type=Path, help="folder of reference whale photographs"
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=f"where to write the centroid (default: {DEFAULT_OUTPUT})",
    )
    parser.add_argument(
        "--device", default=_default_device(), help="torch device (cpu/mps/cuda)"
    )
    args = parser.parse_args()

    print(f"Loading CLIP model {CLIP_MODEL_ID} on {args.device}...")
    model = CLIPModel.from_pretrained(CLIP_MODEL_ID).to(args.device)
    processor = CLIPProcessor.from_pretrained(CLIP_MODEL_ID)

    print(f"Species folder: {args.images_dir}")
    print(f"Output path: {args.output}")

    centroid = compute_species_centroid(model, processor, args.device, args.images_dir)
    save_centroid(centroid, args.output)

    print("Centroid computation complete!")


if __name__ == "__main__":
    main()
