"""The single app-facing entry point for image generation.

Adapts the provider SDK wrappers in app/services/host_model_service.py to the
ImageGenerationRequest/Result types that GeneratedImagesService consumes.
Provider selection is driven by ``settings.model_provider`` and fixed at import
time in the ``image_generation_provider`` singleton.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from logging import getLogger
from typing import Any, Dict, Optional

from PIL.Image import Image as InferenceImage

from app.core.settings import settings
from app.services.host_model_service import (
    HuggingFaceHostService,
    ModelInferenceError,
    ReplicateHostService,
)

logger = getLogger(__name__)

# ModelInferenceError is re-exported so callers depend only on this module.
__all__ = [
    "ImageGenerationProvider",
    "ImageGenerationRequest",
    "ImageGenerationResult",
    "LoraGenerationConfig",
    "ModelInferenceError",
    "get_image_generation_provider",
    "image_generation_provider",
]


@dataclass(frozen=True)
class LoraGenerationConfig:
    weights_url: str
    model_type: str
    scale: float = 0.8
    replicate_model_version: Optional[str] = None


@dataclass(frozen=True)
class ImageGenerationRequest:
    prompt: str
    lora: Optional[LoraGenerationConfig] = None


@dataclass
class ImageGenerationResult:
    image: InferenceImage
    generation_parameters: Dict[str, Any]


class ImageGenerationProvider(ABC):
    """Provider-neutral generation interface consumed by GeneratedImagesService."""

    @abstractmethod
    async def generate(
        self, request: ImageGenerationRequest
    ) -> Optional[ImageGenerationResult]:
        """Generate an image for the given request."""


class ReplicateImageGenerationProvider(ImageGenerationProvider):
    """Routes to ReplicateHostService, with LoRA support."""

    def __init__(self, host_service: Optional[ReplicateHostService] = None):
        self.host_service = host_service or ReplicateHostService()

    async def generate(
        self, request: ImageGenerationRequest
    ) -> Optional[ImageGenerationResult]:
        if request.lora:
            result = await self.host_service.generate_image_with_lora(
                prompt=request.prompt,
                lora_weights_url=request.lora.weights_url,
                model_type=request.lora.model_type,
                lora_scale=request.lora.scale,
                replicate_model_version=request.lora.replicate_model_version,
            )
        else:
            result = await self.host_service.generate_image(request.prompt)

        if not result:
            return None

        image, generation_parameters = result
        return ImageGenerationResult(
            image=image,
            generation_parameters=generation_parameters,
        )


class HuggingFaceImageGenerationProvider(ImageGenerationProvider):
    """Routes to HuggingFaceHostService; LoRA overrides are not supported."""

    def __init__(self, host_service: Optional[HuggingFaceHostService] = None):
        self.host_service = host_service or HuggingFaceHostService()

    async def generate(
        self, request: ImageGenerationRequest
    ) -> Optional[ImageGenerationResult]:
        if request.lora:
            logger.warning(
                "HuggingFace image generation does not support LoRA overrides; using base generation"
            )

        result = await self.host_service.generate_image(request.prompt)
        if not result:
            return None

        image, generation_parameters = result
        return ImageGenerationResult(
            image=image,
            generation_parameters=generation_parameters,
        )


def get_image_generation_provider(
    provider: str = "replicate",
) -> ImageGenerationProvider:
    """Instantiate the provider named by ``settings.model_provider``."""
    providers = {
        "huggingface": HuggingFaceImageGenerationProvider,
        "replicate": ReplicateImageGenerationProvider,
    }

    provider_class = providers.get(provider.lower().strip())
    if not provider_class:
        raise ValueError(
            f"Unknown provider: {provider}. Available: {list(providers.keys())}"
        )

    return provider_class()


image_generation_provider = get_image_generation_provider(settings.model_provider)
