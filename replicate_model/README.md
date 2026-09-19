# SDXL Base Model with Dynamic LoRA Loading — Replicate Deployment

This directory contains the Cog configuration to deploy a generic SDXL base model to Replicate that loads any HuggingFace-hosted SDXL LoRA adapter at inference time. One deployed model serves every species adapter the app trains or imports, instead of one Replicate model per LoRA.

## Deployed Model

The original author's public deployment, which the backend targets by default:

```text
aryamandalal/sdxl_base_for_adapters:4da2be1d5d3f9feb73fed433021a39bb67d46845e7ef9a45c8bb7b47de8ee0cd
```

## How It Works

`predict.py` loads `stabilityai/stable-diffusion-xl-base-1.0` (fp16) once per container in `setup()`. Each prediction can name a LoRA through the `lora_url` input, which is a HuggingFace Hub **repo id** (`owner/name`); direct URLs are not supported because diffusers' `load_lora_weights` treats an `https://` string as a malformed repo id. The adapter is downloaded into `model-cache/`, applied for that request, and kept loaded for consecutive requests that name the same repo.

- Consecutive requests with the same `lora_url` reuse the loaded adapter (no re-download).
- A request without `lora_url` unloads any current adapter and generates with base SDXL.
- A LoRA that fails to load (wrong repo id, private repo, non-SDXL weights) **fails the prediction** with `Failed to load LoRA from <repo>: <error>` after resetting the pipeline to base SDXL. There is no silent fallback: callers record which adapter produced an image, so unlabeled base-SDXL output would corrupt their data.

The Docker image does **not** contain the SDXL weights. `setup()` downloads them from HuggingFace the first time a container boots, so a cold start takes several minutes; warm containers respond in tens of seconds.

## Prerequisites

1. Docker Desktop running.
2. Cog installed (`brew install cog` or see the [cog docs](https://github.com/replicate/cog)).
3. A Replicate account with a CLI auth token.

### Dependencies

The `python_packages` pins in `cog.yaml` (torch 2.1.0, diffusers 0.25.0, peft 0.7.1, `numpy<2`, and so on) are intentionally frozen to the set the published model version was built with. Bumping any of them, especially torch or diffusers, changes LoRA loading behavior; upgrade them together, re-test with `cog predict`, and push a new model version rather than bumping individually.

## Deployment Steps

### 1. Log in to Replicate

```bash
cd replicate_model
cog login
```

Paste your CLI auth token from <https://replicate.com/auth/token>.

### 2. Build and push

Forks must first replace `aryamandalal` in the `image:` line of `cog.yaml` with their own Replicate username, then:

```bash
cog push r8.im/<your-replicate-username>/sdxl_base_for_adapters
```

This builds the image and pushes it to Replicate. The build installs the pinned Python packages only; no model weights are downloaded at build time. Replicate prints the new version id when the push completes.

### 3. Point the backend at your copy

After pushing, set these in `backend/.env` (do not edit `settings.py`):

```bash
REPLICATE_MODEL=<your-replicate-username>/sdxl_base_for_adapters:<version-id>
SDXL_DEV_LORA_MODEL=<your-replicate-username>/sdxl_base_for_adapters:<version-id>
REPLICATE_USERNAME=<your-replicate-username>
```

`REPLICATE_USERNAME` must be the account that owns `REPLICATE_API_TOKEN`; it is where training-job destination models are created.

## Inference Parameters

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `prompt` | str | `"a humpback whale breaching in the ocean"` | Text prompt for image generation |
| `negative_prompt` | str | `"low quality, blurry, distorted, artificial"` | What to avoid in the image |
| `width` | int | 1024 | Output width (256–2048) |
| `height` | int | 1024 | Output height (256–2048) |
| `num_inference_steps` | int | 50 | Number of denoising steps (1–100) |
| `guidance_scale` | float | 7.5 | Classifier-free guidance scale (1.0–20.0) |
| `num_outputs` | int | 1 | Number of images to generate (1–4) |
| `seed` | int | random | Random seed for reproducibility |
| `lora_url` | str | None | HuggingFace repo id (`owner/name`) of an SDXL LoRA adapter; direct URLs are not supported. Leave blank for base SDXL |
| `lora_scale` | float | 0.8 | Scale factor for LoRA weights (0.0–2.0); only applied when an adapter is loaded |

## Testing Locally

```bash
# Base SDXL (no adapter)
cog predict -i prompt="a humpback whale breaching in the ocean"

# With a LoRA adapter (third-party example repo; see THIRD_PARTY_NOTICES.md)
cog predict -i prompt="a humpback whale" -i lora_url="henrysun9074/drone-humpback-whale-lora-1"

# With custom scale
cog predict -i prompt="a humpback whale" -i lora_url="henrysun9074/drone-humpback-whale-lora-1" -i lora_scale=0.6
```

The first local run downloads the SDXL weights into `model-cache/` (gitignored).

## Backend Integration

The backend already targets this deployment. `replicate_model` and `sdxl_dev_lora_model` in `backend/app/core/settings.py` default to the version id above, and the SDXL branch of `ReplicateHostService._run_lora_inference_sync` in `backend/app/services/host_model_service.py` (called from `generate_image_with_lora`) passes `lora_url` and `lora_scale` exactly as this model expects. The backend is expected to pass the HuggingFace repo id (`lora_models.external_url`), not the cached `weights_url`, which is why `lora_url` is a repo id and not a resolved file URL. Nothing needs to change in the backend to use the published model; a fork only overrides the environment variables listed in step 3.

## Troubleshooting

1. **Docker not running** — open Docker Desktop and wait for it to finish starting before running `cog push`.
2. **Build fails** — ensure Docker has at least 8 GB RAM and 20 GB disk. Try `cog build` first to isolate build errors.
3. **Prediction fails with `Failed to load LoRA from ...`** — check that the repo id is correct, the repo is public, and it contains SDXL-compatible safetensors. The model does not fall back to base SDXL in this case.
4. **First prediction is very slow** — expected: a cold container downloads about 7 GB of SDXL weights before it can serve.

## Cost Considerations

- Building and pushing: free (runs locally).
- Running predictions: charged per GPU-second on Replicate.
- First prediction after a cold start: several minutes (SDXL weights download plus load to GPU).
- Subsequent predictions: roughly 20–30 s at 1024×1024 with 50 steps; faster when the same LoRA is already loaded.
