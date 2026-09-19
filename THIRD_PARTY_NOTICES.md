# Third-Party Notices

EcoLoop is licensed under the GNU General Public License v3.0 (see [LICENSE](LICENSE)). The items below are included in, or used by, this repository under their own licenses, which continue to apply.

## Vendored code

### `training/train_dreambooth_lora_sdxl.py`

Copyright 2025 The HuggingFace Inc. team. Licensed under the Apache License, Version 2.0.

An unmodified copy (line endings normalized to LF) of `examples/dreambooth/train_dreambooth_lora_sdxl.py` from <https://github.com/huggingface/diffusers>, taken from a `main`-branch snapshot between v0.32.2 and v0.33.0 (the file calls `check_min_version("0.33.0.dev0")`). The original license header is preserved at the top of the file. Full license text: <https://www.apache.org/licenses/LICENSE-2.0>.

## Fonts

### Aileron

`frontend/src/app/fonts/Aileron-SemiBold.woff2` and `Aileron-Bold.woff2`, by Sora Sagano. Released under CC0 1.0 Universal (public domain dedication): <http://dotcolon.net/font/aileron>.

### Caveat

Loaded through `next/font/google` in `frontend/src/app/layout.tsx`. Next.js downloads the font files from Google Fonts at build time and self-hosts them with the build output; no font file is stored in this repository. Licensed under the SIL Open Font License 1.1: <https://fonts.google.com/specimen/Caveat>.

### Plusquam Sans (removed)

Earlier private versions of the frontend bundled a Plusquam Sans WOFF2 file. It is a commercially licensed typeface and was removed before the public release; nothing in this repository references it.

## Machine-learning models

None of these models is distributed with this repository. The backend calls them through Replicate (or HuggingFace, when `MODEL_PROVIDER=huggingface`), and the scoring model is downloaded from the HuggingFace Hub at first use. Their licenses govern the generated images and any downstream use.

| Model | Used for | License |
| --- | --- | --- |
| FLUX.1 [dev] (`black-forest-labs/flux-dev-lora` on Replicate, via `FLUX_DEV_LORA_MODEL`; `replicate/fast-flux-trainer` for training) | `flux` image generation and LoRA training | FLUX.1 [dev] Non-Commercial License, Black Forest Labs: <https://github.com/black-forest-labs/flux/blob/main/model_licenses/LICENSE-FLUX1-dev>. Commercial use of the model or its outputs requires a separate license from Black Forest Labs. |
| Stable Diffusion XL 1.0 (`stabilityai/stable-diffusion-xl-base-1.0`, the base of `replicate_model/` and of `stability-ai/sdxl` used for training) | `sdxl` image generation and LoRA training | CreativeML Open RAIL++-M License, Stability AI: <https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/blob/main/LICENSE.md>. Carries use-based restrictions (Attachment A). |
| `madebyollin/sdxl-vae-fp16-fix` (used by `training/train_loras.ipynb`) | fp16-safe VAE for SDXL training | MIT: <https://huggingface.co/madebyollin/sdxl-vae-fp16-fix> |
| CLIP ViT-B/32 (`openai/clip-vit-base-patch32`) | Automated image scoring (`backend/app/services/clip_service.py`) | MIT: <https://github.com/openai/CLIP/blob/main/LICENSE> |

`backend/whale_species_centroid.pt` is a 1x512 tensor derived from CLIP ViT-B/32 image embeddings of reference humpback-whale photographs. The reference photographs are not part of this repository.

## Third-party LoRA adapters referenced but not included

The code and documentation reference LoRA adapters published by others on the HuggingFace Hub as examples and defaults. They are not part of this repository, are not covered by its license, and are subject to whatever terms their authors set:

- `MaxTGH/drone-humpback-whale-lora-advanced-lr2` — default model of `HuggingFaceHostService` in `backend/app/services/host_model_service.py`.
- `henrysun9074/drone-humpback-whale-lora-1` — the seeded "system default" LoRA row in `backend/supabase/migrations/20251201_add_lora_models_and_training_jobs.sql` and the `cog predict` example in `replicate_model/README.md`.

The per-species adapters trained with `training/train_loras.ipynb` are likewise not committed (`training/**/*.safetensors` is gitignored).

## Names, logos and media

"Duke University" and "Duke Marine Robotics & Remote Sensing (MaRRS) Lab" are used in this repository only to describe where the project originated. They are not licensed by this project and must not be used to imply endorsement of a fork or derivative. The EcoLoop logo and the photographs and video under `frontend/public/` are project media, not source code; they are not covered by the GPL and should be replaced in a fork. The hero videos and photos were stripped of location (GPS) and camera metadata before publication.

## Dependencies

Runtime and development dependencies are installed from package registries and are not vendored: see `backend/requirements.txt`, `backend/requirements-dev.txt`, `frontend/package.json` and `replicate_model/cog.yaml` for the exact packages and versions, each of which carries its own license.
