"""
Cog predictor for SDXL base with per-request LoRA adapter loading.

The SDXL base pipeline is loaded once in ``setup``. Each prediction may name a
HuggingFace Hub repo containing an SDXL-compatible LoRA; the adapter is fetched
and loaded into the pipeline for that request and cached for consecutive requests
that name the same repo. This lets one deployed Replicate model serve every
species adapter the backend trains, instead of pushing one model per LoRA.

``lora_url`` is a Hub repo id (``owner/name``), not an HTTP URL: the diffusers
``load_lora_weights`` call accepts a repo id, a local path or a state dict, and
treats an ``https://`` string as a malformed repo id. The backend is expected to
pass the HuggingFace repo id (``lora_models.external_url``), not the cached
``weights_url``.
"""

import os
from typing import List

import torch
from cog import BasePredictor, Input, Path
from diffusers import StableDiffusionXLPipeline

MODEL_CACHE = "model-cache"
SDXL_MODEL_ID = "stabilityai/stable-diffusion-xl-base-1.0"


class Predictor(BasePredictor):
    """Serve SDXL text-to-image with an optional, hot-swappable LoRA adapter."""

    def setup(self) -> None:
        """Load the SDXL base pipeline onto the GPU once per container."""

        print("Loading SDXL base model...")

        self.pipe = StableDiffusionXLPipeline.from_pretrained(
            SDXL_MODEL_ID,
            torch_dtype=torch.float16,
            variant="fp16",
            use_safetensors=True,
            cache_dir=MODEL_CACHE,
        )

        self.pipe.to("cuda")
        self.pipe.enable_vae_slicing()

        # Repo id of the adapter currently loaded into the pipeline, or None for
        # base SDXL. Consecutive requests for the same adapter skip the reload.
        self._current_lora = None

        print("SDXL base model setup complete!")

    def _load_lora(self, lora_url: str) -> None:
        """Swap in the adapter at ``lora_url``, unloading any previous one first."""
        if self._current_lora is not None:
            print(f"Unloading previous LoRA: {self._current_lora}")
            self.pipe.unload_lora_weights()
            self._current_lora = None

        print(f"Loading LoRA weights from: {lora_url}")
        # use_safetensors=True refuses the pickle (.bin) fallback for a repo the
        # caller chose, so a repo without safetensors weights fails to load.
        self.pipe.load_lora_weights(
            lora_url, cache_dir=MODEL_CACHE, use_safetensors=True
        )
        self._current_lora = lora_url
        print(f"Successfully loaded LoRA: {lora_url}")

    def _reset_lora(self) -> None:
        """Return the pipeline to base SDXL after a failed adapter load.

        A partially applied load can leave adapter layers attached, so the
        unload is attempted even when we are not sure one is present.
        """
        try:
            self.pipe.unload_lora_weights()
        except Exception:
            pass
        self._current_lora = None

    def predict(
        self,
        prompt: str = Input(
            description="Text prompt for image generation",
            default="a humpback whale breaching in the ocean",
        ),
        negative_prompt: str = Input(
            description="Negative prompt to guide what not to generate",
            default="low quality, blurry, distorted, artificial",
        ),
        width: int = Input(
            description="Width of output image",
            default=1024,
            ge=256,
            le=2048,
        ),
        height: int = Input(
            description="Height of output image",
            default=1024,
            ge=256,
            le=2048,
        ),
        num_inference_steps: int = Input(
            description="Number of denoising steps",
            default=50,
            ge=1,
            le=100,
        ),
        guidance_scale: float = Input(
            description="Scale for classifier-free guidance",
            default=7.5,
            ge=1.0,
            le=20.0,
        ),
        num_outputs: int = Input(
            description="Number of images to generate",
            default=1,
            ge=1,
            le=4,
        ),
        seed: int = Input(
            description="Random seed. Leave blank to randomize the seed",
            default=None,
        ),
        lora_url: str = Input(
            description=(
                "HuggingFace repo ID (owner/name) of an SDXL LoRA adapter. "
                "Direct URLs are not supported. Leave blank for base SDXL."
            ),
            default=None,
        ),
        lora_scale: float = Input(
            description="Scale factor for LoRA weights",
            default=0.8,
            ge=0.0,
            le=2.0,
        ),
    ) -> List[Path]:
        """Generate ``num_outputs`` images, applying ``lora_url`` when given.

        A LoRA that fails to load makes the whole prediction fail rather than
        silently falling back to base SDXL: callers record which adapter
        produced an image, so an unlabeled fallback would corrupt their data.
        """

        if lora_url and lora_url != self._current_lora:
            try:
                self._load_lora(lora_url)
            except Exception as e:
                self._reset_lora()
                raise ValueError(f"Failed to load LoRA from {lora_url}: {e}") from e
        elif not lora_url and self._current_lora is not None:
            print("No LoRA requested, unloading current LoRA.")
            self.pipe.unload_lora_weights()
            self._current_lora = None

        # Only pass the LoRA scale when an adapter is loaded; with base SDXL the
        # kwarg is meaningless.
        cross_attention_kwargs = {"scale": lora_scale} if self._current_lora else None

        if seed is None:
            seed = int.from_bytes(os.urandom(2), "big")

        print(f"Using seed: {seed}")
        generator = torch.Generator("cuda").manual_seed(seed)

        output_paths = []

        for i in range(num_outputs):
            print(f"Generating image {i + 1}/{num_outputs}...")

            image = self.pipe(
                prompt=prompt,
                negative_prompt=negative_prompt,
                width=width,
                height=height,
                num_inference_steps=num_inference_steps,
                guidance_scale=guidance_scale,
                generator=generator,
                cross_attention_kwargs=cross_attention_kwargs,
            ).images[0]

            output_path = f"/tmp/output_{i}.png"
            image.save(output_path)
            output_paths.append(Path(output_path))

            print(f"Saved image to {output_path}")

        return output_paths
