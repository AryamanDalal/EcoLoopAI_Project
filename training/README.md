# Training

This directory contains the LoRA fine-tuning code used to produce the whale-species LoRA adapters that the EcoLoop inference pipeline (`replicate_model/` plus `backend/app/services/host_model_service.py`) loads at generation time. It is the training half of the project; `replicate_model/` and `backend/` are the inference half. Nothing here runs at request time.

## What's here

| File | What it is |
| --- | --- |
| `train_dreambooth_lora_sdxl.py` | Vendored, unmodified copy of HuggingFace `diffusers`' DreamBooth + LoRA example script for Stable Diffusion XL (Apache-2.0, "Copyright 2025 The HuggingFace Inc. team"; see [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md)). It is a `main`-branch snapshot that requires `diffusers >= 0.33` (`check_min_version("0.33.0.dev0")`), kept here so the exact script `train_loras.ipynb` runs is preserved. Generic and CLI-driven: takes a base model, an instance data directory, an instance prompt and standard hyperparameters, and writes LoRA adapter weights. |
| `train_loras.ipynb` | The notebook that produced the blue-whale and minke-whale adapters. Runs the vendored script once per species via `accelerate launch`, using `stabilityai/stable-diffusion-xl-base-1.0` + `madebyollin/sdxl-vae-fp16-fix`, 1024 px resolution, 500 steps, instance prompts `"a photo of a sks blue whale"` / `"a photo of a sks minke whale"`. Each run writes `pytorch_lora_weights.safetensors` under `/content/output/<species>_lora/`; the last cell zips both folders for download. Its install cell pulls the latest `diffusers[training]`, `accelerate`, `transformers`, `peft`, `bitsandbytes`, `safetensors` and `huggingface_hub` releases, which satisfy the script's minimum version. Meant for Google Colab. |
| `ecoloop_toy_blue_whale.ipynb` | A blue-whale-specific research notebook exploring whether an automated caption → train → generate → critique → refine → re-score loop improves LoRA output quality. Captions training images with Qwen2.5-VL-7B, trains a captioned SDXL LoRA, generates and SigLIP-2-scores a prompt/seed grid, has Qwen critique and rewrite prompts for a second img2img refinement pass, and LoRA-fine-tunes SigLIP-2 itself as a domain-specific scorer. It pins `diffusers==0.30.3` and downloads that release's copy of `train_dreambooth_lora_sdxl.py` from GitHub into the Colab runtime instead of using the vendored file, so its recipe is reproducible independently of this directory. Intended for Colab with an A100 and a mounted Google Drive; resumable via a `state.json` checkpoint. Exploratory: it does not feed adapters into the backend today, but documents the evaluation methodology behind the shipped LoRAs. |

## Relationship to `replicate_model/` and the backend

1. **Here (offline, Colab/GPU):** a notebook runs the DreamBooth-LoRA script (the vendored copy for `train_loras.ipynb`; a pinned v0.30.3 download for the toy notebook) against a small set of per-species images and produces a `pytorch_lora_weights.safetensors` adapter.
2. **Publish:** the adapter is uploaded to a HuggingFace Hub model repo, the same way the third-party adapters this project references are hosted (`MaxTGH/drone-humpback-whale-lora-advanced-lr2`, the default of `HuggingFaceHostService` in `backend/app/services/host_model_service.py`, and `henrysun9074/drone-humpback-whale-lora-1`, the seeded system default and the `cog predict` example in `replicate_model/README.md`).
3. **Inference:** `replicate_model/` deploys a generic SDXL base model to Replicate (`replicate_model/predict.py`) that accepts a `lora_url` input naming any HuggingFace-hosted SDXL LoRA by **repo id** (`owner/name`, not a URL) and applies it at generation time, so no redeployment is needed per adapter.
4. **Backend:** `ReplicateHostService.generate_image_with_lora` and `_run_lora_inference_sync` in `backend/app/services/host_model_service.py` supply `lora_url` / `lora_scale` when a user generates with a specific adapter, and `HuggingFaceService.validate_lora_repo` / `get_lora_url` in `backend/app/services/huggingface_service.py` validate and resolve arbitrary HuggingFace LoRA repos for the "import a HuggingFace LoRA" path.

In short: this directory is *how* the adapters were made; `replicate_model/` and the backend are *how* they get used.

## Trained weights

The `.safetensors` files produced by these notebooks are **not committed to this repo** (`training/**/*.safetensors` is gitignored), consistent with how the rest of the pipeline treats LoRA adapters as externally hosted.

The blue-whale and minke-whale adapters have **not yet been published** to a public HuggingFace repo. To use them, reproduce them with `train_loras.ipynb` (below) and upload the resulting `pytorch_lora_weights.safetensors` to a model repo under your own HuggingFace account. Once you have a repo id, there are two ways to use it:

- Pass it as the `lora_url` input when calling the deployed Replicate model directly (see `replicate_model/README.md`), or
- Import it in the app via **Tool → Train → Import from HuggingFace** (`POST /api/v1/lora/models/validate-hf` then `POST /api/v1/lora/models/import-hf`), which validates the repo with `HuggingFaceService.validate_lora_repo` and makes it selectable in the generation tool.

`SDXL_DEV_LORA_MODEL` in the backend settings is the Replicate *inference model* (`replicate_model/`) that loads these adapters, not an adapter itself; do not put a LoRA repo id there.

## How to run

Both notebooks are designed for Google Colab, not local execution (they assume a Colab GPU runtime and, for the toy notebook, a mounted Google Drive).

### `train_loras.ipynb` — reproduce the adapters

1. Open the notebook in Colab and set Runtime → Change runtime type → GPU.
2. Upload `train_dreambooth_lora_sdxl.py` to the Colab files panel (or copy it from Drive as the commented cell shows).
3. Upload blue whale images to `/content/data/blue_whale/` and minke whale images to `/content/data/minke_whale/`.
4. Run all cells top to bottom. Each species trains for 500 steps: roughly 10–15 minutes on an A100, but 1–2 hours on a free-tier T4, close to its 16 GB VRAM limit (keep `--gradient_checkpointing` and `--use_8bit_adam` enabled).
5. The last cell zips and downloads both output folders; upload each `pytorch_lora_weights.safetensors` to your own HuggingFace Hub model repo.

### `ecoloop_toy_blue_whale.ipynb` — the evaluation pipeline

1. Open in Colab with an A100 runtime; mount Google Drive when prompted.
2. Set the base output path (the notebook's `BASE` config, near the top) to a writable folder on your own Drive, and point the data-loading cell at your own blue whale image folder.
3. Run cells top to bottom. Every phase is resumable via `state.json`, so a Colab disconnect just needs a re-run from the top.
4. Outputs (captions, generations, scores, and a final `reports/report.md`) are written under your configured Drive run directory, not into this repo.

### Dependencies

Both notebooks install their own dependencies in their first cells; there is no `requirements.txt` for this directory. Only the toy notebook pins versions (`diffusers==0.30.3` and the matching script download). `train_loras.ipynb` installs the latest releases, which is what the vendored script's `diffusers >= 0.33` requirement needs; if you want a byte-for-byte reproducible run, pin the versions that were current when you ran it.
