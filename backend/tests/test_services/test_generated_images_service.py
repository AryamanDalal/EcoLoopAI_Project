import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID, uuid4

from PIL import Image

from app.models import (
    GeneratedImages,
    Images,
    Prompts,
    PublicImageStatusEnum,
    WhaleSpecies,
)
from app.services.generated_images_service import GeneratedImagesService
from app.services.image_generation_provider import (
    ImageGenerationResult,
    ModelInferenceError,
)


class TestGeneratedImagesService:

    @pytest.fixture
    def mock_generated_images_repo(self):
        return AsyncMock()

    @pytest.fixture
    def mock_prompts_repo(self):
        return AsyncMock()

    @pytest.fixture
    def mock_images_repo(self):
        return AsyncMock()

    @pytest.fixture
    def mock_whale_species_repo(self):
        return AsyncMock()

    @pytest.fixture
    def mock_generation_provider(self):
        provider = MagicMock()
        provider.generate = AsyncMock()
        return provider

    @pytest.fixture
    def generated_images_service(
        self,
        mock_generated_images_repo,
        mock_prompts_repo,
        mock_images_repo,
        mock_whale_species_repo,
        mock_generation_provider,
    ):
        return GeneratedImagesService(
            repository=mock_generated_images_repo,
            prompts_repo=mock_prompts_repo,
            images_repo=mock_images_repo,
            whale_species_repo=mock_whale_species_repo,
            generation_provider=mock_generation_provider,
        )

    @pytest.fixture
    def sample_pil_image(self):
        return Image.new("RGB", (100, 100), color="blue")

    @pytest.mark.asyncio
    @patch("app.services.clip_service.get_clip_service_instance")
    @patch("app.services.generated_images_service.supabase_storage")
    async def test_generate_and_save_image_success(
        self,
        mock_storage,
        mock_get_clip_service_instance,
        generated_images_service,
        mock_generated_images_repo,
        mock_generation_provider,
        mock_prompts_repo,
        mock_images_repo,
        mock_whale_species_repo,
        sample_whale_species,
        sample_image,
        sample_prompt,
        sample_generated_image,
        sample_pil_image,
    ):
        user_id = UUID("d49e599f-9522-4283-bba4-54accd757264")
        prompt_text = "Humpback whale"
        species_name = "Humpback Whale"
        public_url = "https://example.com/generated.jpg"
        generation_params = {
            "model": "test-model",
            "guidance_scale": 7.5,
            "num_inference_steps": 50,
            "seed": 12345,
            "prompt": prompt_text,
        }

        # Mock the CLIP service so this test doesn't download the real CLIP
        # model from HuggingFace or make a real HTTP request for the image.
        mock_clip_service = MagicMock()
        mock_clip_service.evaluate_and_update_image = AsyncMock(
            return_value=(0.85, PublicImageStatusEnum.CLIP_PASSED)
        )
        mock_get_clip_service_instance.return_value = mock_clip_service

        mock_generation_provider.generate.return_value = ImageGenerationResult(
            image=sample_pil_image,
            generation_parameters=generation_params,
        )
        mock_storage.upload_generated_image = AsyncMock(return_value=public_url)
        mock_whale_species_repo.get_by_name.return_value = WhaleSpecies(
            **sample_whale_species
        )
        mock_prompts_repo.insert.return_value = Prompts(**sample_prompt)
        mock_images_repo.insert.return_value = Images(**sample_image)
        mock_generated_images_repo.insert.return_value = GeneratedImages(
            **sample_generated_image
        )

        result = await generated_images_service.generate_and_save_image(
            prompt_text=prompt_text,
            user_id=user_id,
            species_name=species_name,
            is_freeform=True,
        )

        assert result is not None
        generated_image, url, clip_score, clip_status = result
        assert isinstance(generated_image, GeneratedImages)
        assert url == public_url
        assert clip_score == 0.85
        assert clip_status == PublicImageStatusEnum.CLIP_PASSED.value
        mock_generation_provider.generate.assert_called_once()
        generation_request = mock_generation_provider.generate.await_args.args[0]
        assert generation_request.prompt == prompt_text
        assert generation_request.lora is None
        mock_storage.upload_generated_image.assert_called_once()
        mock_whale_species_repo.get_by_name.assert_called_once_with(species_name)
        mock_prompts_repo.insert.assert_called_once()
        mock_images_repo.insert.assert_called_once()
        mock_generated_images_repo.insert.assert_called_once()
        mock_clip_service.evaluate_and_update_image.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_generate_and_save_image_inference_fails(
        self, generated_images_service, mock_generation_provider
    ):
        user_id = uuid4()
        prompt_text = "A whale"
        mock_generation_provider.generate.return_value = None

        result = await generated_images_service.generate_and_save_image(
            prompt_text=prompt_text,
            user_id=user_id,
        )

        assert result is None
        mock_generation_provider.generate.assert_called_once()
        generation_request = mock_generation_provider.generate.await_args.args[0]
        assert generation_request.prompt == prompt_text

    @pytest.mark.asyncio
    @patch("app.services.generated_images_service.lora_service")
    @patch("app.services.generated_images_service.supabase_storage")
    async def test_generate_and_save_image_with_lora_success(
        self,
        mock_storage,
        mock_lora_service,
        generated_images_service,
        mock_generated_images_repo,
        mock_generation_provider,
        mock_prompts_repo,
        mock_images_repo,
        sample_image,
        sample_prompt,
        sample_generated_image,
        sample_pil_image,
    ):
        user_id = uuid4()
        prompt_text = "A humpback in moonlight"
        lora_model_id = uuid4()
        public_url = "https://example.com/generated-lora.jpg"

        mock_lora_service.get_model_for_inference = AsyncMock(
            return_value=MagicMock(
                weights_url="https://example.com/lora.safetensors",
                external_url=None,
                model_type="flux",
            )
        )
        mock_generation_provider.generate.return_value = ImageGenerationResult(
            image=sample_pil_image,
            generation_parameters={
                "model": "replicate-lora-model",
                "lora_weights": "https://example.com/lora.safetensors",
                "lora_scale": 0.8,
            },
        )
        mock_storage.upload_generated_image = AsyncMock(return_value=public_url)
        mock_prompts_repo.insert.return_value = Prompts(**sample_prompt)
        mock_images_repo.insert.return_value = Images(**sample_image)
        mock_generated_images_repo.insert.return_value = GeneratedImages(
            **sample_generated_image
        )

        result = await generated_images_service.generate_and_save_image(
            prompt_text=prompt_text,
            user_id=user_id,
            lora_model_id=lora_model_id,
        )

        assert result is not None
        generation_request = mock_generation_provider.generate.await_args.args[0]
        assert generation_request.prompt == prompt_text
        assert generation_request.lora is not None
        assert (
            generation_request.lora.weights_url
            == "https://example.com/lora.safetensors"
        )
        assert generation_request.lora.model_type == "flux"
        assert generation_request.lora.scale == 0.8
        insert_payload = mock_generated_images_repo.insert.await_args.args[0]
        assert insert_payload.lora_model_id == lora_model_id

    @pytest.mark.asyncio
    @patch("app.services.clip_service.get_clip_service_instance")
    @patch("app.services.generated_images_service.lora_service")
    @patch("app.services.generated_images_service.supabase_storage")
    async def test_lora_model_id_not_persisted_when_lora_unavailable(
        self,
        mock_storage,
        mock_lora_service,
        mock_get_clip_service_instance,
        generated_images_service,
        mock_generated_images_repo,
        mock_generation_provider,
        mock_prompts_repo,
        mock_images_repo,
        sample_image,
        sample_prompt,
        sample_generated_image,
        sample_pil_image,
    ):
        """When the requested LoRA is missing the base model is used, so the
        generated_images row must not claim that LoRA."""
        mock_lora_service.get_model_for_inference = AsyncMock(return_value=None)
        mock_clip_service = MagicMock()
        mock_clip_service.evaluate_and_update_image = AsyncMock(
            return_value=(0.85, PublicImageStatusEnum.CLIP_PASSED)
        )
        mock_get_clip_service_instance.return_value = mock_clip_service
        mock_generation_provider.generate.return_value = ImageGenerationResult(
            image=sample_pil_image,
            generation_parameters={"model": "base-model"},
        )
        mock_storage.upload_generated_image = AsyncMock(
            return_value="https://example.com/generated.jpg"
        )
        mock_prompts_repo.insert.return_value = Prompts(**sample_prompt)
        mock_images_repo.insert.return_value = Images(**sample_image)
        mock_generated_images_repo.insert.return_value = GeneratedImages(
            **sample_generated_image
        )

        result = await generated_images_service.generate_and_save_image(
            prompt_text="A whale",
            user_id=uuid4(),
            lora_model_id=uuid4(),
        )

        assert result is not None
        assert mock_generation_provider.generate.await_args.args[0].lora is None
        insert_payload = mock_generated_images_repo.insert.await_args.args[0]
        assert insert_payload.lora_model_id is None

    @pytest.mark.asyncio
    @patch("app.services.generated_images_service.lora_service")
    async def test_generate_and_save_image_with_missing_lora_falls_back(
        self,
        mock_lora_service,
        generated_images_service,
        mock_generation_provider,
    ):
        prompt_text = "A whale"

        mock_lora_service.get_model_for_inference = AsyncMock(return_value=None)
        mock_generation_provider.generate.return_value = None

        result = await generated_images_service.generate_and_save_image(
            prompt_text=prompt_text,
            user_id=uuid4(),
            lora_model_id=uuid4(),
        )

        assert result is None
        generation_request = mock_generation_provider.generate.await_args.args[0]
        assert generation_request.prompt == prompt_text
        assert generation_request.lora is None

    @pytest.mark.asyncio
    async def test_generate_and_save_image_propagates_provider_errors(
        self,
        generated_images_service,
        mock_generation_provider,
    ):
        mock_generation_provider.generate.side_effect = ModelInferenceError(
            "Replicate failed",
            status_code=429,
        )

        with pytest.raises(ModelInferenceError):
            await generated_images_service.generate_and_save_image(
                prompt_text="A whale",
                user_id=uuid4(),
            )
