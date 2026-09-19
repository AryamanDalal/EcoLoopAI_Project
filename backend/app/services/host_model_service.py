"""Thin wrappers around each image-generation provider SDK (Replicate, HuggingFace).

Not used by the app directly: app/services/image_generation_provider.py adapts
these to the ImageGenerationRequest/Result types that GeneratedImagesService
consumes, and provider selection is driven by ``settings.model_provider`` there.

Every SDK call here is synchronous, so the async methods hand the blocking work
to ``asyncio.to_thread``. Provider failures are normalised into
:class:`ModelInferenceError`, which the API layer maps to an HTTP status.
"""

import asyncio
from abc import ABC, abstractmethod
from io import BytesIO
from logging import getLogger
from typing import Any, Dict, Optional, Tuple

import httpx
import replicate
import requests
from huggingface_hub import InferenceClient
from PIL import Image
from PIL.Image import Image as InferenceImage

from app.core.settings import settings

logger = getLogger(__name__)


class ModelInferenceError(RuntimeError):
    """Raised when a downstream model provider fails."""

    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


class HostModelService(ABC):
    """Abstract base class for image generation model hosting services."""

    @abstractmethod
    async def generate_image(
        self, prompt: str
    ) -> Optional[Tuple[InferenceImage, Dict[str, Any]]]:
        """
        Generate an image from a text prompt.

        Args:
            prompt: Text description for image generation

        Returns:
            Tuple of (generated_image, generation_parameters) or None if failed
            generation_parameters includes: model, guidance_scale, steps, seed, etc.
        """


class HuggingFaceHostService(HostModelService):
    """HuggingFace Inference API implementation (fal-ai provider, SDXL + LoRA)."""

    # Third-party community LoRA (not trained/owned by this project) used for
    # the HuggingFace-hosted generation mode.
    DEFAULT_MODEL_ID = "MaxTGH/drone-humpback-whale-lora-advanced-lr2"
    GUIDANCE_SCALE = 7.5
    NUM_INFERENCE_STEPS = 30

    def __init__(self, api_token: Optional[str] = None):
        self.api_token = api_token or settings.hf_token
        self.model_id = self.DEFAULT_MODEL_ID

    async def generate_image(
        self, prompt: str
    ) -> Optional[Tuple[InferenceImage, Dict[str, Any]]]:
        if not self.api_token:
            logger.error("HuggingFace API token not configured")
            return None

        try:
            # Passed explicitly so the persisted parameters are what was sent,
            # not assumed provider defaults.
            generation_params = {
                "model": self.model_id,
                "provider": "fal-ai",
                "guidance_scale": self.GUIDANCE_SCALE,
                "num_inference_steps": self.NUM_INFERENCE_STEPS,
                "seed": None,  # not controllable through this API
                "prompt": prompt,
            }

            client = InferenceClient(provider="fal-ai", api_key=self.api_token)

            image: InferenceImage = await asyncio.to_thread(
                client.text_to_image,
                prompt,
                model=self.model_id,
                guidance_scale=self.GUIDANCE_SCALE,
                num_inference_steps=self.NUM_INFERENCE_STEPS,
            )

            logger.info(
                "Image generated with model=%s prompt_length=%d",
                self.model_id,
                len(prompt),
            )
            return (image, generation_params)

        except Exception as e:
            logger.error("Error generating image with HuggingFace: %s", e)
            raise ModelInferenceError(
                "HuggingFace generation failed; see server logs for details."
            ) from e


class ReplicateHostService(HostModelService):
    """Replicate API implementation for image generation."""

    def __init__(self, api_token: Optional[str] = None):
        self.api_token = api_token or settings.replicate_api_token
        self._client: Optional[replicate.Client] = None
        if self.api_token:
            # The default httpx timeout is too short for Replicate, which can
            # take several seconds just to accept the initial POST.
            self._client = replicate.Client(
                api_token=self.api_token,
                timeout=httpx.Timeout(300, connect=30),
            )

    def _run_inference_sync(
        self, prompt: str, generation_params: Dict[str, Any]
    ) -> list[str]:
        """Synchronous Replicate inference; must be called via asyncio.to_thread()."""
        model_id = generation_params["model"]
        # "owner/name" (no version hash) is a deployment; "owner/name:version"
        # is a model version.
        is_deployment = ":" not in model_id

        if is_deployment:
            logger.info("Using deployment API for: %s", model_id)
            deployment = self._client.deployments.get(model_id)
            prediction = deployment.predictions.create(
                input={
                    "prompt": generation_params["prompt"],
                    "num_outputs": 1,
                    "width": generation_params["width"],
                    "height": generation_params["height"],
                    "num_inference_steps": generation_params["num_inference_steps"],
                    "guidance_scale": generation_params["guidance_scale"],
                }
            )
            prediction.wait()
            output = prediction.output
        else:
            logger.info("Using model API for: %s", model_id)
            output = self._client.run(
                model_id,
                input={
                    "prompt": generation_params["prompt"],
                    "num_outputs": 1,
                    "width": generation_params["width"],
                    "height": generation_params["height"],
                    "num_inference_steps": generation_params["num_inference_steps"],
                    "guidance_scale": generation_params["guidance_scale"],
                },
            )

        return [str(item) for item in output] if output else []

    @staticmethod
    def _download_image_sync(image_url: str) -> bytes:
        """Download image bytes; must be called via asyncio.to_thread()."""
        response = requests.get(image_url, timeout=60)
        response.raise_for_status()
        return response.content

    async def generate_image(
        self, prompt: str
    ) -> Optional[Tuple[InferenceImage, Dict[str, Any]]]:
        if not self.api_token:
            logger.error("Replicate API token not configured")
            return None
        if not self._client:
            logger.error("Replicate client failed to initialize")
            return None

        try:
            model_id = settings.replicate_model
            logger.info("Generating image with Replicate model=%s", model_id)

            generation_params: Dict[str, Any] = {
                "model": model_id,
                "guidance_scale": 7.5,
                "num_inference_steps": 50,
                "width": 1024,
                "height": 1024,
                "seed": None,
                "prompt": prompt,
            }

            output = await asyncio.to_thread(
                self._run_inference_sync, prompt, generation_params
            )

            if not output:
                logger.error("No output from Replicate")
                return None

            image_url = output[0]
            logger.info("Image generated, downloading from: %s", image_url)

            image_data = await asyncio.to_thread(self._download_image_sync, image_url)

            image = Image.open(BytesIO(image_data))
            return image, generation_params

        except replicate.exceptions.ReplicateError as exc:
            logger.error(
                "Replicate API returned an error (status %s): %s",
                exc.status,
                exc.detail or exc.title,
            )
            raise ModelInferenceError(
                exc.detail or exc.title or "Replicate request failed.",
                status_code=exc.status or 502,
            ) from exc
        except Exception as e:
            logger.error("Error generating image with Replicate: %s", e, exc_info=True)
            raise ModelInferenceError(
                "Unexpected Replicate failure; see server logs for details."
            ) from e

    def _run_lora_inference_sync(
        self,
        prompt: str,
        model_type: str,
        lora_weights_url: str,
        lora_scale: float,
        generation_params: Dict[str, Any],
        is_baked_in: bool = False,
    ) -> list[str]:
        """Synchronous LoRA inference; must be called via asyncio.to_thread().

        Errors propagate: a failed LoRA run must not silently fall back to the
        base model, because the caller records ``lora_weights`` and the
        ``lora_model_id`` against the resulting image.
        """
        model_id = generation_params["model"]

        if is_baked_in:
            # Replicate-trained SDXL: the LoRA is baked into the trained
            # version, so only the standard parameters are sent.
            logger.info("Running baked-in LoRA model: %s", model_id)
            output = self._client.run(
                model_id,
                input={
                    "prompt": prompt,
                    "num_inference_steps": generation_params["num_inference_steps"],
                    "guidance_scale": generation_params["guidance_scale"],
                    "width": generation_params.get("width", 1024),
                    "height": generation_params.get("height", 1024),
                },
            )
        elif model_type == "flux":
            logger.info("Running Flux LoRA inference: %s", model_id)
            output = self._client.run(
                model_id,
                input={
                    "prompt": prompt,
                    "hf_lora": lora_weights_url,
                    "lora_scale": lora_scale,
                    "num_inference_steps": generation_params["num_inference_steps"],
                    "guidance_scale": generation_params["guidance_scale"],
                    "go_fast": True,
                    "output_format": "webp",
                },
            )
        else:
            logger.info("Running SDXL LoRA inference: %s", model_id)
            output = self._client.run(
                model_id,
                input={
                    "prompt": prompt,
                    "lora_url": lora_weights_url,
                    "lora_scale": lora_scale,
                    "num_outputs": 1,
                    "width": generation_params["width"],
                    "height": generation_params["height"],
                    "num_inference_steps": generation_params["num_inference_steps"],
                    "guidance_scale": generation_params["guidance_scale"],
                },
            )

        return [str(item) for item in output] if output else []

    async def generate_image_with_lora(
        self,
        prompt: str,
        lora_weights_url: str,
        model_type: str,
        lora_scale: float = 0.8,
        replicate_model_version: Optional[str] = None,
    ) -> Optional[Tuple[InferenceImage, Dict[str, Any]]]:
        """
        Generate an image using a custom LoRA model.

        Model selection:
        - Flux (all sources): official flux-dev-lora loader with hf_lora param.
          This holds even for Flux LoRAs trained on Replicate, whose trained
          version is not runnable on its own.
        - SDXL + trained on Replicate: run replicate_model_version directly
          (LoRA baked in).
        - SDXL + HuggingFace import: sdxl-lora loader with lora_url param.
        """
        if not self.api_token or not self._client:
            logger.error("Replicate client not initialized")
            return None

        has_trained_version = (
            replicate_model_version is not None and ":" in replicate_model_version
        )
        is_baked_in = has_trained_version and model_type != "flux"

        if not has_trained_version and not lora_weights_url:
            raise ModelInferenceError(
                "LoRA model has no trained version and no weights URL."
            )

        try:
            if model_type == "flux":
                model_id = settings.flux_dev_lora_model
                logger.info("Running Flux LoRA loader: %s", model_id)
                generation_params: Dict[str, Any] = {
                    "model": model_id,
                    "lora_weights": lora_weights_url,
                    "lora_scale": lora_scale,
                    "num_inference_steps": 28,
                    "guidance_scale": 3.5,
                    "prompt": prompt,
                }
            elif is_baked_in:
                model_id = replicate_model_version
                logger.info("Running trained SDXL model directly: %s", model_id)
                generation_params = {
                    "model": model_id,
                    "num_inference_steps": 50,
                    "guidance_scale": 7.5,
                    "width": 1024,
                    "height": 1024,
                    "prompt": prompt,
                }
            else:
                model_id = settings.sdxl_dev_lora_model
                logger.info("Running SDXL LoRA loader: %s", model_id)
                generation_params = {
                    "model": model_id,
                    "lora_weights": lora_weights_url,
                    "lora_scale": lora_scale,
                    "num_inference_steps": 50,
                    "guidance_scale": 7.5,
                    "width": 1024,
                    "height": 1024,
                    "prompt": prompt,
                }

            output = await asyncio.to_thread(
                self._run_lora_inference_sync,
                prompt,
                model_type,
                lora_weights_url,
                lora_scale,
                generation_params,
                is_baked_in,
            )

            if not output:
                logger.error("No output from LoRA generation")
                return None

            image_url = output[0]
            logger.info("LoRA image generated, downloading from: %s", image_url)

            image_data = await asyncio.to_thread(self._download_image_sync, image_url)

            image = Image.open(BytesIO(image_data))
            return image, generation_params

        except replicate.exceptions.ReplicateError as exc:
            logger.error(
                "Replicate LoRA API error (status %s): %s",
                exc.status,
                exc.detail or exc.title,
            )
            raise ModelInferenceError(
                exc.detail or exc.title or "LoRA generation failed.",
                status_code=exc.status or 502,
            ) from exc
        except Exception as e:
            logger.error("Error generating image with LoRA: %s", e, exc_info=True)
            raise ModelInferenceError(
                "LoRA generation failed; see server logs for details."
            ) from e
