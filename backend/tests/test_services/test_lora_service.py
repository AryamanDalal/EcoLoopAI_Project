"""
Tests for LoraService.
Covers list_available_models, get_model, get_model_for_inference,
validate_huggingface, import_huggingface_model, create_from_training,
get_system_default, update_model, and delete_model.
"""

import pytest
from unittest.mock import AsyncMock, patch
from uuid import uuid4
from datetime import datetime

from app.services.lora_service import AvailableLoraModel, LoraService
from app.models import LoraModels, LoraModelsUpdate
from app.services.huggingface_service import HFValidationResult


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_lora(**overrides) -> LoraModels:
    """Build a minimal LoraModels instance."""
    defaults = dict(
        id=uuid4(),
        name="Test LoRA",
        description="A test model",
        trigger_word="whale",
        source_type="huggingface",
        model_type="flux",
        weights_url="https://storage.example.com/weights.safetensors",
        external_url="https://huggingface.co/test/model/resolve/main/weights.safetensors",
        replicate_model_version=None,
        user_id=uuid4(),
        is_public=True,
        is_active=True,
        thumbnail_url=None,
        training_job_id=None,
        version=1,
        parent_model_id=None,
        sample_images=None,
        metadata=None,
        created_at=datetime(2025, 6, 1),
        updated_at=datetime(2025, 6, 1),
    )
    defaults.update(overrides)
    return LoraModels.model_validate(defaults)


# ---------------------------------------------------------------------------
# Test class
# ---------------------------------------------------------------------------


class TestLoraService:

    @pytest.fixture
    def mock_repo(self):
        return AsyncMock()

    @pytest.fixture
    def service(self, mock_repo):
        svc = LoraService.__new__(LoraService)
        svc.repository = mock_repo
        return svc

    # -----------------------------------------------------------------------
    # list_available_models
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_list_available_models_returns_responses(self, service, mock_repo):
        """Should convert LoraModels to AvailableLoraModel list."""
        user_id = uuid4()
        model = _make_lora(user_id=user_id)
        mock_repo.get_available_for_user = AsyncMock(return_value=[model])

        result = await service.list_available_models(user_id)

        assert len(result) == 1
        assert isinstance(result[0], AvailableLoraModel)
        assert result[0].id == model.id
        assert result[0].is_owner is True

    @pytest.mark.asyncio
    async def test_list_available_models_other_user_not_owner(self, service, mock_repo):
        """is_owner should be False when the model belongs to someone else."""
        owner_id = uuid4()
        viewer_id = uuid4()
        model = _make_lora(user_id=owner_id)
        mock_repo.get_available_for_user = AsyncMock(return_value=[model])

        result = await service.list_available_models(viewer_id)

        assert result[0].is_owner is False

    @pytest.mark.asyncio
    async def test_list_available_models_empty(self, service, mock_repo):
        """Should return an empty list when no models are available."""
        mock_repo.get_available_for_user = AsyncMock(return_value=[])

        result = await service.list_available_models(uuid4())
        assert result == []

    @pytest.mark.asyncio
    async def test_list_available_models_no_user_id_on_model(self, service, mock_repo):
        """is_owner should be False when model.user_id is None."""
        model = _make_lora(user_id=None)
        mock_repo.get_available_for_user = AsyncMock(return_value=[model])

        result = await service.list_available_models(uuid4())
        assert result[0].is_owner is False

    # -----------------------------------------------------------------------
    # get_model
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_get_model_returns_public_model(self, service, mock_repo):
        """Public model should be accessible by any user."""
        model = _make_lora(is_public=True)
        mock_repo.get_by_id = AsyncMock(return_value=model)

        result = await service.get_model(model.id, uuid4())

        assert result is not None
        assert result.id == model.id

    @pytest.mark.asyncio
    async def test_get_model_returns_own_private_model(self, service, mock_repo):
        """Owner should access their own private model."""
        user_id = uuid4()
        model = _make_lora(user_id=user_id, is_public=False)
        mock_repo.get_by_id = AsyncMock(return_value=model)

        result = await service.get_model(model.id, user_id)

        assert result is not None

    @pytest.mark.asyncio
    async def test_get_model_denies_private_model_other_user(self, service, mock_repo):
        """Non-owner should not access a private model."""
        owner_id = uuid4()
        other_id = uuid4()
        model = _make_lora(user_id=owner_id, is_public=False)
        mock_repo.get_by_id = AsyncMock(return_value=model)

        result = await service.get_model(model.id, other_id)

        assert result is None

    @pytest.mark.asyncio
    async def test_get_model_not_found(self, service, mock_repo):
        mock_repo.get_by_id = AsyncMock(return_value=None)

        result = await service.get_model(uuid4(), uuid4())
        assert result is None

    # -----------------------------------------------------------------------
    # get_model_for_inference
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_get_model_for_inference_active(self, service, mock_repo):
        model = _make_lora(is_active=True)
        mock_repo.get_by_id = AsyncMock(return_value=model)

        result = await service.get_model_for_inference(model.id)

        assert result is not None
        assert result.id == model.id

    @pytest.mark.asyncio
    async def test_get_model_for_inference_inactive_returns_none(
        self, service, mock_repo
    ):
        model = _make_lora(is_active=False)
        mock_repo.get_by_id = AsyncMock(return_value=model)

        result = await service.get_model_for_inference(model.id)
        assert result is None

    @pytest.mark.asyncio
    async def test_get_model_for_inference_not_found(self, service, mock_repo):
        mock_repo.get_by_id = AsyncMock(return_value=None)

        result = await service.get_model_for_inference(uuid4())
        assert result is None

    # -----------------------------------------------------------------------
    # validate_huggingface
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    @patch("app.services.lora_service.huggingface_service")
    async def test_validate_huggingface_delegates(self, mock_hf, service):
        expected = HFValidationResult(is_valid=True, model_type="flux")
        mock_hf.validate_lora_repo = AsyncMock(return_value=expected)

        result = await service.validate_huggingface("fofr/flux-model")

        assert result.is_valid is True
        mock_hf.validate_lora_repo.assert_called_once_with("fofr/flux-model")

    # -----------------------------------------------------------------------
    # import_huggingface_model
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    @patch("app.services.lora_service.supabase_storage")
    @patch("app.services.lora_service.huggingface_service")
    async def test_import_huggingface_model_success(
        self, mock_hf, mock_storage, service, mock_repo
    ):
        """Happy path: valid repo, weights cached, model created."""
        user_id = uuid4()
        validation = HFValidationResult(
            is_valid=True,
            model_type="flux",
            suggested_trigger_word="whale",
            weights_file="pytorch_lora_weights.safetensors",
            repo_info={"id": "test/model"},
        )
        mock_hf.validate_lora_repo = AsyncMock(return_value=validation)
        mock_hf.get_lora_url.return_value = (
            "https://hf.co/test/model/resolve/main/pytorch_lora_weights.safetensors"
        )
        mock_hf.download_weights = AsyncMock(return_value=b"weights_data")
        mock_storage.upload_lora_weights = AsyncMock(
            return_value="https://storage.example.com/cached.safetensors"
        )

        created_model = _make_lora(user_id=user_id)
        mock_repo.insert = AsyncMock(return_value=created_model)

        result = await service.import_huggingface_model(
            user_id=user_id,
            hf_repo_id="test/model",
            name="Test Import",
            trigger_word="whale",
            model_type="flux",
            cache_weights=True,
        )

        assert result is not None
        assert result.id == created_model.id
        mock_repo.insert.assert_called_once()

    @pytest.mark.asyncio
    @patch("app.services.lora_service.huggingface_service")
    async def test_import_huggingface_model_invalid_repo(
        self, mock_hf, service, mock_repo
    ):
        """Should return None when validation fails."""
        mock_hf.validate_lora_repo = AsyncMock(
            return_value=HFValidationResult(
                is_valid=False,
                error_message="No weights found",
            )
        )

        result = await service.import_huggingface_model(
            user_id=uuid4(),
            hf_repo_id="bad/repo",
            name="Bad Model",
            trigger_word=None,
            model_type="flux",
        )

        assert result is None

    @pytest.mark.asyncio
    @patch("app.services.lora_service.supabase_storage")
    @patch("app.services.lora_service.huggingface_service")
    async def test_import_huggingface_model_cache_failure_uses_external(
        self, mock_hf, mock_storage, service, mock_repo
    ):
        """When weight caching fails, should still insert with external_url only."""
        user_id = uuid4()
        validation = HFValidationResult(
            is_valid=True,
            model_type="sdxl",
            weights_file="lora.safetensors",
            repo_info={"id": "test/model"},
        )
        mock_hf.validate_lora_repo = AsyncMock(return_value=validation)
        mock_hf.get_lora_url.return_value = (
            "https://hf.co/test/model/resolve/main/lora.safetensors"
        )
        mock_hf.download_weights = AsyncMock(side_effect=Exception("download failed"))

        created_model = _make_lora(user_id=user_id, weights_url=None)
        mock_repo.insert = AsyncMock(return_value=created_model)

        result = await service.import_huggingface_model(
            user_id=user_id,
            hf_repo_id="test/model",
            name="Model",
            trigger_word="trigger",
            model_type="sdxl",
            cache_weights=True,
        )

        assert result is not None
        mock_repo.insert.assert_called_once()
        insert_arg = mock_repo.insert.call_args[0][0]
        # weights_url should be None because caching failed
        assert insert_arg.weights_url is None

    @pytest.mark.asyncio
    @patch("app.services.lora_service.huggingface_service")
    async def test_import_huggingface_model_exception_returns_none(
        self, mock_hf, service, mock_repo
    ):
        """General exceptions should be caught and None returned."""
        mock_hf.validate_lora_repo = AsyncMock(
            side_effect=Exception("unexpected error")
        )

        result = await service.import_huggingface_model(
            user_id=uuid4(),
            hf_repo_id="test/model",
            name="Model",
            trigger_word=None,
            model_type="flux",
        )

        assert result is None

    # -----------------------------------------------------------------------
    # create_from_training
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_create_from_training_success(self, service, mock_repo):
        user_id = uuid4()
        training_job_id = uuid4()
        created_model = _make_lora(user_id=user_id, source_type="replicate_trained")
        mock_repo.insert = AsyncMock(return_value=created_model)

        result = await service.create_from_training(
            user_id=user_id,
            name="Trained Model",
            trigger_word="whale",
            model_type="flux",
            weights_url="https://replicate.delivery/weights.tar",
            replicate_model_version="v1",
            training_job_id=training_job_id,
        )

        assert result is not None
        assert result.id == created_model.id
        mock_repo.insert.assert_called_once()
        insert_arg = mock_repo.insert.call_args[0][0]
        assert insert_arg.source_type == "replicate_trained"
        assert insert_arg.training_job_id == training_job_id

    @pytest.mark.asyncio
    async def test_create_from_training_with_parent_increments_version(
        self, service, mock_repo
    ):
        user_id = uuid4()
        parent_model = _make_lora(version=2, source_type="replicate_trained")
        created_model = _make_lora(
            user_id=user_id,
            source_type="replicate_trained",
            version=3,
            parent_model_id=parent_model.id,
        )
        mock_repo.get_by_id = AsyncMock(return_value=parent_model)
        mock_repo.insert = AsyncMock(return_value=created_model)

        result = await service.create_from_training(
            user_id=user_id,
            name="Retrained Model",
            trigger_word="whale",
            model_type="flux",
            weights_url="https://replicate.delivery/weights.tar",
            replicate_model_version="v2",
            training_job_id=uuid4(),
            parent_model_id=parent_model.id,
        )

        assert result is not None
        insert_arg = mock_repo.insert.call_args[0][0]
        assert insert_arg.version == 3
        assert insert_arg.parent_model_id == parent_model.id

    @pytest.mark.asyncio
    async def test_create_from_training_exception_returns_none(
        self, service, mock_repo
    ):
        mock_repo.insert = AsyncMock(side_effect=Exception("db error"))

        result = await service.create_from_training(
            user_id=uuid4(),
            name="Model",
            trigger_word="t",
            model_type="flux",
            weights_url="url",
            replicate_model_version=None,
            training_job_id=uuid4(),
        )
        assert result is None

    # -----------------------------------------------------------------------
    # get_system_default
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_get_system_default(self, service, mock_repo):
        model = _make_lora(source_type="system_default")
        mock_repo.get_system_default = AsyncMock(return_value=model)

        result = await service.get_system_default()

        assert result is not None
        mock_repo.get_system_default.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_system_default_none(self, service, mock_repo):
        mock_repo.get_system_default = AsyncMock(return_value=None)
        result = await service.get_system_default()
        assert result is None

    # -----------------------------------------------------------------------
    # update_model
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_update_model_as_owner(self, service, mock_repo):
        user_id = uuid4()
        model = _make_lora(user_id=user_id)
        updated = _make_lora(user_id=user_id, name="Updated Name")

        mock_repo.get_by_id = AsyncMock(return_value=model)
        mock_repo.update = AsyncMock(return_value=updated)

        update_data = LoraModelsUpdate(name="Updated Name")
        result = await service.update_model(model.id, user_id, update_data)

        assert result is not None
        mock_repo.update.assert_called_once_with(model.id, update_data)

    @pytest.mark.asyncio
    async def test_update_model_non_owner_returns_none(self, service, mock_repo):
        model = _make_lora(user_id=uuid4())
        mock_repo.get_by_id = AsyncMock(return_value=model)

        update_data = LoraModelsUpdate(name="Hack")
        result = await service.update_model(model.id, uuid4(), update_data)

        assert result is None

    @pytest.mark.asyncio
    async def test_update_model_not_found(self, service, mock_repo):
        mock_repo.get_by_id = AsyncMock(return_value=None)

        result = await service.update_model(
            uuid4(), uuid4(), LoraModelsUpdate(name="X")
        )
        assert result is None

    # -----------------------------------------------------------------------
    # delete_model
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_delete_model_as_owner(self, service, mock_repo):
        user_id = uuid4()
        model = _make_lora(user_id=user_id)
        mock_repo.get_by_id = AsyncMock(return_value=model)
        mock_repo.delete = AsyncMock(return_value=True)

        result = await service.delete_model(model.id, user_id)

        assert result is True
        mock_repo.delete.assert_called_once_with(model.id)

    @pytest.mark.asyncio
    async def test_delete_model_non_owner_returns_false(self, service, mock_repo):
        model = _make_lora(user_id=uuid4())
        mock_repo.get_by_id = AsyncMock(return_value=model)

        result = await service.delete_model(model.id, uuid4())
        assert result is False

    @pytest.mark.asyncio
    async def test_delete_model_not_found(self, service, mock_repo):
        mock_repo.get_by_id = AsyncMock(return_value=None)
        result = await service.delete_model(uuid4(), uuid4())
        assert result is False
