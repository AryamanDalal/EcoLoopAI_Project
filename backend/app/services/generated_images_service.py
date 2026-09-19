"""Text-to-image generation pipeline: provider call, storage, DB records, CLIP.

One call to ``generate_and_save_image`` produces a ``prompts`` row, an
``images`` row (starting PENDING_CLIP), a ``generated_images`` row with the
exact provider parameters, and a CLIP verdict. The provider is abstracted by
app/services/image_generation_provider.py so Replicate/HuggingFace details and
LoRA handling stay out of this module.
"""

import asyncio
from typing import Optional
from uuid import UUID, uuid4
from logging import getLogger
from io import BytesIO

from app.models import (
    ImagesInsert,
    ImagesUpdate,
    GeneratedImages,
    GeneratedImagesInsert,
    PromptsInsert,
)
from app.db.supabase import (
    SupabaseGeneratedImagesRepository as GeneratedImagesRepo,
    SupabasePromptsRepository as PromptsRepo,
    SupabaseImagesRepository as ImagesRepo,
    SupabaseWhaleSpeciesRepository as WhaleSpeciesRepo,
)
from app.models.enum_types import PublicImageStatusEnum

from app.core.request_context import get_request_id
from app.services.supabase_storage_service import supabase_storage
from app.services.image_generation_provider import (
    ImageGenerationProvider,
    ImageGenerationRequest,
    LoraGenerationConfig,
    ModelInferenceError,
    image_generation_provider,
)
from app.services.lora_service import lora_service

logger = getLogger(__name__)


class GeneratedImagesService:
    """Runs one text-to-image generation and records it across four tables."""

    def __init__(
        self,
        repository: Optional[GeneratedImagesRepo] = None,
        prompts_repo: Optional[PromptsRepo] = None,
        images_repo: Optional[ImagesRepo] = None,
        whale_species_repo: Optional[WhaleSpeciesRepo] = None,
        generation_provider: Optional[ImageGenerationProvider] = None,
    ):
        self.repository = repository or GeneratedImagesRepo()
        self.prompts_repo = prompts_repo or PromptsRepo()
        self.images_repo = images_repo or ImagesRepo()
        self.whale_species_repo = whale_species_repo or WhaleSpeciesRepo()
        self.generation_provider = generation_provider or image_generation_provider

    async def generate_and_save_image(
        self,
        prompt_text: str,
        user_id: UUID,
        species_name: Optional[str] = None,
        selected_tags: Optional[list[int]] = None,
        is_freeform: bool = True,
        lora_model_id: Optional[UUID] = None,
    ) -> Optional[tuple[GeneratedImages, str, Optional[float], str]]:
        """
        Generate an AI image and save it to the database with full metadata.

        Args:
            prompt_text: Text prompt for image generation
            user_id: UUID of the user generating the image
            species_name: Optional whale species name
            selected_tags: Optional list of tag IDs for structured prompts
            is_freeform: Whether this is a freeform prompt (True) or tag-based (False)
            lora_model_id: Optional LoRA model to apply. If it is missing,
                inactive or has no weights, the base model is used and the
                stored record carries ``lora_model_id=None``.

        Returns:
            Tuple of (GeneratedImages, public_url, clip_score, clip_status), or
            None on any failure other than a provider error.

        Raises:
            ModelInferenceError: re-raised so the API can report the upstream
                provider's status; every other exception is logged and yields None.
        """
        try:
            lora_config = None
            if lora_model_id:
                lora_model = await lora_service.get_model_for_inference(lora_model_id)
                if not lora_model:
                    logger.warning(
                        "LoRA model %s not found or inactive; generating with the "
                        "base model request_id=%s",
                        lora_model_id,
                        get_request_id(),
                    )
                else:
                    lora_url = lora_model.weights_url or lora_model.external_url
                    if not lora_url:
                        logger.warning(
                            "LoRA model missing weights lora_model_id=%s request_id=%s",
                            lora_model_id,
                            get_request_id(),
                        )
                    else:
                        lora_config = LoraGenerationConfig(
                            weights_url=lora_url,
                            model_type=lora_model.model_type,
                            scale=0.8,
                            replicate_model_version=lora_model.replicate_model_version,
                        )

            result = await self.generation_provider.generate(
                ImageGenerationRequest(
                    prompt=prompt_text,
                    lora=lora_config,
                )
            )

            if not result:
                logger.error("Image inference failed")
                return None

            inference_image = result.image
            generation_params = result.generation_parameters
            logger.info(
                "Image generated request_id=%s params=%s",
                get_request_id(),
                generation_params,
            )

            image_buffer = BytesIO()
            inference_image.save(image_buffer, format="JPEG", quality=95)
            image_data = image_buffer.getvalue()

            # Upload to storage with retry (transient DNS/network failures are common)
            public_url = None
            for attempt in range(3):
                public_url = await supabase_storage.upload_generated_image(
                    image_data=image_data, original_filename="generated.jpg"
                )
                if public_url:
                    break
                logger.warning(
                    "Storage upload attempt=%d request_id=%s failed, retrying",
                    attempt + 1,
                    get_request_id(),
                )
                if attempt < 2:
                    await asyncio.sleep(2**attempt)

            if not public_url:
                logger.error(
                    "Failed to upload generated image after retries request_id=%s",
                    get_request_id(),
                )
                return None

            # Resolve species name to ID
            species_id = None
            if species_name:
                species = await self.whale_species_repo.get_by_name(species_name)
                species_id = species.id if species else None
                if species:
                    logger.info(
                        "Resolved generation species=%s species_id=%s request_id=%s",
                        species_name,
                        species_id,
                        get_request_id(),
                    )

            # Create prompt record
            prompt_id = uuid4()
            prompt_data = PromptsInsert(
                id=prompt_id,
                final_prompt=prompt_text,
                freeform_text=prompt_text if is_freeform else None,
                is_freeform=is_freeform,
                selected_tags=selected_tags,
                species_id=species_id,
                user_id=user_id,
            )

            prompt = await self.prompts_repo.insert(prompt_data)
            if not prompt:
                logger.error(
                    "Failed to create prompt record request_id=%s", get_request_id()
                )
                return None

            image_id = uuid4()
            image_insert = ImagesInsert(
                id=image_id,
                file_path=public_url,
                image_type="generated",
                user_id=user_id,
                species_id=species_id,
                description=prompt_text,
                status=PublicImageStatusEnum.PENDING_CLIP,
            )

            image = await self.images_repo.insert(image_insert)
            if not image:
                logger.error(
                    "Failed to create image record request_id=%s", get_request_id()
                )
                return None

            # Run CLIP evaluation (non-fatal; mark as CLIP_FAILED on error)
            final_clip_score: Optional[float] = None
            final_clip_status = PublicImageStatusEnum.PENDING_CLIP.value
            try:
                from app.services.clip_service import get_clip_service_instance

                clip_svc = get_clip_service_instance()
                final_clip_score, clip_status = (
                    await clip_svc.evaluate_and_update_image(
                        image_id=image_id,
                        image_url=public_url,
                    )
                )
                final_clip_status = clip_status.value
                logger.info(
                    "CLIP scored generated image %s: score=%.4f status=%s request_id=%s",
                    image_id,
                    final_clip_score,
                    clip_status,
                    get_request_id(),
                )
            except Exception as clip_exc:
                logger.warning(
                    "CLIP evaluation failed for generated image %s request_id=%s: %s",
                    image_id,
                    get_request_id(),
                    clip_exc,
                )
                final_clip_status = PublicImageStatusEnum.CLIP_FAILED.value
                await self.images_repo.update(
                    image_id,
                    ImagesUpdate(status=PublicImageStatusEnum.CLIP_FAILED),
                )

            # lora_model_id is only recorded when a LoRA was actually applied,
            # so the row never claims an adapter that fell back to the base model.
            generation_batch_id = uuid4()
            generated_image_data = GeneratedImagesInsert(
                image_id=image_id,
                prompt_id=prompt_id,
                generation_batch_id=generation_batch_id,
                generation_parameters=generation_params,
                guidance_scale=generation_params.get("guidance_scale"),
                inference_steps=generation_params.get("num_inference_steps"),
                model_id=generation_params.get("model"),
                seed=generation_params.get("seed"),
                lora_model_id=lora_model_id if lora_config else None,
            )

            generated_image = await self.repository.insert(generated_image_data)
            if not generated_image:
                logger.error(
                    "Failed to create generated_images record request_id=%s",
                    get_request_id(),
                )
                return None

            logger.info(
                "Successfully generated and saved image_id=%s prompt_id=%s batch_id=%s request_id=%s",
                image_id,
                prompt_id,
                generation_batch_id,
                get_request_id(),
            )

            return (generated_image, public_url, final_clip_score, final_clip_status)

        except ModelInferenceError as exc:
            logger.error(
                "Upstream model provider failed request_id=%s: %s",
                get_request_id(),
                exc,
            )
            raise
        except Exception as e:
            logger.error(
                "Error in generate_and_save_image request_id=%s: %s",
                get_request_id(),
                e,
                exc_info=True,
            )
            return None


generated_images_service = GeneratedImagesService()
