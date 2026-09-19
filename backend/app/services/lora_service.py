"""LoRA model catalogue: HuggingFace imports, trained-model records, access.

Models are shared across all users by design (``is_public=True`` on every
import and training result): the app is a single-lab tool where one
researcher's adapter is meant to be usable by colleagues. Ownership checks
only gate mutation (update/delete), not use.
"""

from __future__ import annotations
from typing import Optional, List
from uuid import UUID, uuid4
from logging import getLogger
from dataclasses import dataclass

from app.models import LoraModels, LoraModelsInsert, LoraModelsUpdate
from app.db.supabase import SupabaseLoraModelsRepository
from app.services.huggingface_service import huggingface_service, HFValidationResult
from app.services.supabase_storage_service import supabase_storage

logger = getLogger(__name__)


@dataclass
class AvailableLoraModel:
    """A LoRA model as listed for a given viewer (``is_owner`` is viewer-relative).

    Distinct from the API schema ``LoraModelResponse``; the endpoint converts
    this into that.
    """

    id: UUID
    name: str
    description: Optional[str]
    trigger_word: Optional[str]
    source_type: str
    model_type: str
    weights_url: Optional[str]
    external_url: Optional[str]
    thumbnail_url: Optional[str]
    version: int
    parent_model_id: Optional[UUID]
    is_owner: bool
    created_at: str


class LoraService:
    """Lists, imports, records and guards LoRA models."""

    def __init__(self, repository: Optional[SupabaseLoraModelsRepository] = None):
        self.repository = repository or SupabaseLoraModelsRepository()

    async def list_available_models(self, user_id: UUID) -> List[AvailableLoraModel]:
        """
        Get all LoRA models available to a user.
        Includes public models and user's own models.
        """
        models = await self.repository.get_available_for_user(user_id)

        return [
            AvailableLoraModel(
                id=model.id,
                name=model.name,
                description=model.description,
                trigger_word=model.trigger_word,
                source_type=model.source_type,
                model_type=model.model_type,
                weights_url=model.weights_url,
                external_url=model.external_url,
                thumbnail_url=model.thumbnail_url,
                version=model.version,
                parent_model_id=model.parent_model_id,
                is_owner=model.user_id == user_id if model.user_id else False,
                created_at=model.created_at.isoformat(),
            )
            for model in models
        ]

    async def get_model(self, model_id: UUID, user_id: UUID) -> Optional[LoraModels]:
        """
        Get a specific LoRA model by ID.
        Validates that the user has access to the model.
        """
        model = await self.repository.get_by_id(model_id)

        if not model:
            return None

        # Check access: public models or user's own models
        if model.is_public or model.user_id == user_id:
            return model

        # User doesn't have access
        logger.warning(
            "User %s attempted to access model %s without permission",
            user_id,
            model_id,
        )
        return None

    async def get_model_for_inference(self, model_id: UUID) -> Optional[LoraModels]:
        """
        Get a LoRA model for inference purposes.
        Returns the model with all necessary inference data.
        """
        model = await self.repository.get_by_id(model_id)

        if not model or not model.is_active:
            return None

        return model

    async def validate_huggingface(self, hf_repo_id: str) -> HFValidationResult:
        """
        Validate a HuggingFace repository contains a valid LoRA model.
        """
        return await huggingface_service.validate_lora_repo(hf_repo_id)

    async def import_huggingface_model(
        self,
        user_id: UUID,
        hf_repo_id: str,
        name: str,
        trigger_word: Optional[str],
        model_type: str,
        cache_weights: bool = True,
    ) -> Optional[LoraModels]:
        """
        Import a LoRA model from HuggingFace.

        Args:
            user_id: User importing the model
            hf_repo_id: HuggingFace repository ID
            name: Display name for the model
            trigger_word: Trigger word for the model
            model_type: 'flux' or 'sdxl'
            cache_weights: Whether to cache weights in Supabase storage

        Returns:
            Created LoraModels record or None if failed
        """
        try:
            # Validate the repository first
            validation = await huggingface_service.validate_lora_repo(hf_repo_id)

            if not validation.is_valid:
                logger.error("Invalid HuggingFace repo: %s", validation.error_message)
                return None

            # Get the external URL for the weights
            external_url = huggingface_service.get_lora_url(
                hf_repo_id, validation.weights_file
            )

            weights_url = None

            # Optionally cache weights in Supabase storage
            if cache_weights and validation.weights_file:
                try:
                    logger.info(
                        "Caching weights from %s/%s",
                        hf_repo_id,
                        validation.weights_file,
                    )
                    weights_data = await huggingface_service.download_weights(
                        hf_repo_id, validation.weights_file
                    )

                    # Upload to Supabase storage
                    weights_url = await supabase_storage.upload_lora_weights(
                        weights_data=weights_data,
                        user_id=str(user_id),
                        model_name=name.replace(" ", "_").lower(),
                    )
                    logger.info("Cached weights to: %s", weights_url)
                except Exception as e:
                    # Fall back to the external repo id; the loaders can fetch
                    # from the Hub directly.
                    logger.warning("Failed to cache weights, using external URL: %s", e)

            # Create the model record
            model_id = uuid4()
            model_insert = LoraModelsInsert(
                id=model_id,
                name=name,
                description=f"Imported from HuggingFace: {hf_repo_id}",
                trigger_word=trigger_word or validation.suggested_trigger_word,
                source_type="huggingface",
                model_type=model_type or validation.model_type or "flux",
                weights_url=weights_url,
                external_url=external_url,
                user_id=user_id,
                is_public=True,  # shared-lab default, see module docstring
                is_active=True,
                metadata={
                    "hf_repo_id": hf_repo_id,
                    "weights_file": validation.weights_file,
                    "repo_info": validation.repo_info,
                },
            )

            model = await self.repository.insert(model_insert)

            if model:
                logger.info("Imported HF model '%s' (ID: %s)", name, model_id)

            return model

        except Exception as e:
            logger.error("Error importing HuggingFace model: %s", e, exc_info=True)
            return None

    async def create_from_training(
        self,
        user_id: UUID,
        name: str,
        trigger_word: str,
        model_type: str,
        weights_url: Optional[str],
        replicate_model_version: Optional[str],
        training_job_id: UUID,
        parent_model_id: Optional[UUID] = None,
    ) -> Optional[LoraModels]:
        """
        Create a LoRA model record from completed training.
        Called by TrainingService when training completes.
        """
        try:
            version = 1
            if parent_model_id is not None:
                parent_model = await self.repository.get_by_id(parent_model_id)
                if parent_model is None:
                    logger.warning(
                        "Parent LoRA model %s was not found while creating retrained model",
                        parent_model_id,
                    )
                else:
                    version = parent_model.version + 1

            model_id = uuid4()
            model_insert = LoraModelsInsert(
                id=model_id,
                name=name,
                description="Trained via Replicate",
                trigger_word=trigger_word,
                source_type="replicate_trained",
                model_type=model_type,
                weights_url=weights_url,
                replicate_model_version=replicate_model_version,
                user_id=user_id,
                is_public=True,  # shared-lab default, see module docstring
                is_active=True,
                training_job_id=training_job_id,
                version=version,
                parent_model_id=parent_model_id,
            )

            model = await self.repository.insert(model_insert)

            if model:
                logger.info("Created trained model '%s' (ID: %s)", name, model_id)

            return model

        except Exception as e:
            logger.error("Error creating trained model: %s", e, exc_info=True)
            return None

    async def get_system_default(self) -> Optional[LoraModels]:
        """Get the system default LoRA model"""
        return await self.repository.get_system_default()

    async def update_model(
        self, model_id: UUID, user_id: UUID, update_data: LoraModelsUpdate
    ) -> Optional[LoraModels]:
        """
        Update a LoRA model (only if user owns it).
        """
        model = await self.repository.get_by_id(model_id)

        if not model or model.user_id != user_id:
            logger.warning("User %s cannot update model %s", user_id, model_id)
            return None

        return await self.repository.update(model_id, update_data)

    async def delete_model(self, model_id: UUID, user_id: UUID) -> bool:
        """
        Delete a LoRA model (only if user owns it).
        """
        model = await self.repository.get_by_id(model_id)

        if not model or model.user_id != user_id:
            logger.warning("User %s cannot delete model %s", user_id, model_id)
            return False

        return await self.repository.delete(model_id)


# Singleton instance
lora_service = LoraService()
