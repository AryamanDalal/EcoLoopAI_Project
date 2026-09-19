"""Validates and imports LoRA adapters hosted on the HuggingFace Hub.

Used by LoraService when a researcher imports an existing adapter by repo id.
Validation checks that the repo holds a ``.safetensors`` weights file, guesses
whether it targets Flux or SDXL (from tags, repo name, then adapter_config.json)
and tries to pull a trigger word out of the README. All ``huggingface_hub``
calls are blocking network I/O, so the async methods run them in a thread.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from logging import getLogger
from typing import Any, Dict, Optional

from huggingface_hub import HfApi, hf_hub_download
from huggingface_hub.utils import RepositoryNotFoundError

from app.core.settings import settings

logger = getLogger(__name__)


@dataclass
class HFValidationResult:
    """Result of validating a HuggingFace LoRA repository."""

    is_valid: bool
    model_type: Optional[str] = None  # 'flux' or 'sdxl'
    suggested_name: Optional[str] = None
    suggested_trigger_word: Optional[str] = None
    weights_file: Optional[str] = None
    error_message: Optional[str] = None
    repo_info: Optional[Dict[str, Any]] = None


class HuggingFaceService:
    """Validates and downloads HuggingFace-hosted LoRA models."""

    # Known file patterns for LoRA weights, most specific first.
    LORA_WEIGHT_PATTERNS = [
        "pytorch_lora_weights.safetensors",
        "lora_weights.safetensors",
        "adapter_model.safetensors",
        "lora.safetensors",
        "*.safetensors",  # Fallback to any safetensors file
    ]

    FLUX_INDICATORS = ["flux", "black-forest-labs"]
    SDXL_INDICATORS = ["sdxl", "stable-diffusion-xl", "stabilityai"]

    def __init__(self):
        self.api = HfApi(token=settings.hf_token)

    async def validate_lora_repo(self, repo_id: str) -> HFValidationResult:
        """
        Validate that a HuggingFace repository contains a compatible LoRA model.

        Args:
            repo_id: HuggingFace repository ID (e.g., "fofr/flux-80s-cyberpunk")

        Returns:
            HFValidationResult with validation status and metadata
        """
        try:
            repo_info = await asyncio.to_thread(
                self.api.repo_info, repo_id, repo_type="model"
            )
            files = await asyncio.to_thread(
                self.api.list_repo_files, repo_id, repo_type="model"
            )
            files_lower = [f.lower() for f in files]

            logger.info("Validating HF repo '%s', found %d files", repo_id, len(files))

            weights_file = self._find_weights_file(files)
            if not weights_file:
                return HFValidationResult(
                    is_valid=False,
                    error_message="No LoRA weights file (.safetensors) found in repository",
                )

            has_adapter_config = "adapter_config.json" in files_lower
            model_type = await self._detect_model_type(repo_id, files, repo_info)
            suggested_name = repo_id.split("/")[-1].replace("-", " ").title()
            trigger_word = await self._extract_trigger_word(repo_id, files)

            return HFValidationResult(
                is_valid=True,
                model_type=model_type,
                suggested_name=suggested_name,
                suggested_trigger_word=trigger_word,
                weights_file=weights_file,
                repo_info={
                    "id": repo_info.id,
                    "author": repo_info.author,
                    "downloads": getattr(repo_info, "downloads", None),
                    "likes": getattr(repo_info, "likes", None),
                    "has_adapter_config": has_adapter_config,
                },
            )

        except RepositoryNotFoundError:
            return HFValidationResult(
                is_valid=False,
                error_message=f"Repository '{repo_id}' not found on HuggingFace",
            )
        except Exception as e:
            logger.error("Error validating HF repo '%s': %s", repo_id, e)
            return HFValidationResult(
                is_valid=False,
                error_message=f"Error validating repository: {str(e)}",
            )

    def _find_weights_file(self, files: list[str]) -> Optional[str]:
        """Find the LoRA weights file in the repository."""
        files_lower = {f.lower(): f for f in files}

        for pattern in self.LORA_WEIGHT_PATTERNS:
            if pattern == "*.safetensors":
                for f in files:
                    if f.endswith(".safetensors"):
                        return f
            elif pattern.lower() in files_lower:
                return files_lower[pattern.lower()]

        return None

    @staticmethod
    def _download_text_file(repo_id: str, filename: str) -> str:
        """Blocking: fetch a small text file from the Hub via the local cache."""
        path = hf_hub_download(repo_id, filename, token=settings.hf_token)
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()

    async def _detect_model_type(
        self, repo_id: str, files: list[str], repo_info: Any
    ) -> str:
        """Detect whether the LoRA targets Flux or SDXL; defaults to Flux."""
        tags = getattr(repo_info, "tags", []) or []
        tags_str = " ".join(tags).lower()

        for indicator in self.FLUX_INDICATORS:
            if indicator in tags_str:
                return "flux"

        for indicator in self.SDXL_INDICATORS:
            if indicator in tags_str:
                return "sdxl"

        repo_lower = repo_id.lower()
        for indicator in self.FLUX_INDICATORS:
            if indicator in repo_lower:
                return "flux"

        for indicator in self.SDXL_INDICATORS:
            if indicator in repo_lower:
                return "sdxl"

        if "adapter_config.json" in files:
            try:
                config = json.loads(
                    await asyncio.to_thread(
                        self._download_text_file, repo_id, "adapter_config.json"
                    )
                )
                base_model = config.get("base_model_name_or_path", "").lower()

                for indicator in self.FLUX_INDICATORS:
                    if indicator in base_model:
                        return "flux"

                for indicator in self.SDXL_INDICATORS:
                    if indicator in base_model:
                        return "sdxl"

            except Exception as e:
                logger.warning("Could not read adapter_config.json: %s", e)

        # Flux is the more common target for recently published adapters.
        logger.info(
            "Could not determine model type for '%s', defaulting to 'flux'", repo_id
        )
        return "flux"

    async def _extract_trigger_word(
        self, repo_id: str, files: list[str]
    ) -> Optional[str]:
        """Best-effort trigger word from the README ("trigger word: xyz")."""
        readme_files = [f for f in files if f.lower() in ["readme.md", "readme.txt"]]

        trigger_patterns = [
            "trigger word:",
            "trigger:",
            "instance prompt:",
            "activation word:",
        ]

        for readme_file in readme_files:
            try:
                content = (
                    await asyncio.to_thread(
                        self._download_text_file, repo_id, readme_file
                    )
                ).lower()

                for pattern in trigger_patterns:
                    if pattern in content:
                        idx = content.find(pattern)
                        remainder = content[idx + len(pattern) :].strip()
                        # Either a quoted phrase or the first bare word.
                        if remainder.startswith('"') or remainder.startswith("'"):
                            end_quote = remainder.find(remainder[0], 1)
                            if end_quote > 0:
                                return remainder[1:end_quote]
                        else:
                            words = remainder.split()
                            if words:
                                return words[0].strip("`*_")

            except Exception as e:
                logger.warning("Could not read %s: %s", readme_file, e)

        return None

    def get_lora_url(self, repo_id: str, weights_file: Optional[str] = None) -> str:
        """Return the identifier stored as ``lora_models.external_url``.

        This is deliberately the bare HuggingFace repo id, not an HTTP URL. The
        deployed Cog predictor (replicate_model/) passes the value straight to
        diffusers' ``load_lora_weights``, which accepts a Hub repo id and
        resolves the weights file itself; the Flux loader's ``hf_lora`` input
        likewise expects a repo id. ``weights_file`` is recorded separately in
        the model's metadata for the Supabase weight cache.
        """
        return repo_id

    async def download_weights(self, repo_id: str, weights_file: str) -> bytes:
        """
        Download LoRA weights from HuggingFace.

        Args:
            repo_id: HuggingFace repository ID
            weights_file: Name of the weights file to download

        Returns:
            Raw bytes of the weights file
        """
        try:
            file_path = await asyncio.to_thread(
                hf_hub_download, repo_id, weights_file, token=settings.hf_token
            )
            with open(file_path, "rb") as f:
                return f.read()
        except Exception as e:
            logger.error(
                "Error downloading weights from '%s/%s': %s", repo_id, weights_file, e
            )
            raise


huggingface_service = HuggingFaceService()
