"""
Tests for ReplicateHostService LoRA routing.
Covers the Flux hf_lora path (including Replicate-trained Flux LoRAs) and the
SDXL baked-in path, with the Replicate client mocked.
"""

from io import BytesIO
from unittest.mock import MagicMock, patch

import pytest
from PIL import Image

from app.services.host_model_service import (
    ModelInferenceError,
    ReplicateHostService,
)


def _png_bytes() -> bytes:
    buf = BytesIO()
    Image.new("RGB", (8, 8), color="blue").save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture
def service():
    svc = ReplicateHostService.__new__(ReplicateHostService)
    svc.api_token = "r8_test"
    svc._client = MagicMock()
    svc._client.run.return_value = ["https://replicate.delivery/out.png"]
    return svc


@pytest.fixture(autouse=True)
def no_download():
    with patch.object(
        ReplicateHostService, "_download_image_sync", return_value=_png_bytes()
    ):
        yield


@pytest.fixture(autouse=True)
def settings_patch():
    with patch("app.services.host_model_service.settings") as mock:
        mock.flux_dev_lora_model = "black-forest-labs/flux-dev-lora"
        mock.sdxl_dev_lora_model = "owner/sdxl-loader:abc"
        yield mock


class TestGenerateImageWithLora:

    @pytest.mark.asyncio
    async def test_flux_trained_on_replicate_still_passes_hf_lora(self, service):
        """A Flux LoRA with a Replicate-trained version must go through the
        flux-dev-lora loader with hf_lora, not the baked-in branch."""
        result = await service.generate_image_with_lora(
            prompt="a humpback whale",
            lora_weights_url="owner/flux-whale-lora",
            model_type="flux",
            replicate_model_version="owner/flux-whale-lora:deadbeef",
        )

        assert result is not None
        _image, params = result
        assert params["model"] == "black-forest-labs/flux-dev-lora"
        assert params["lora_weights"] == "owner/flux-whale-lora"

        service._client.run.assert_called_once()
        model_arg, kwargs = (
            service._client.run.call_args.args[0],
            service._client.run.call_args.kwargs,
        )
        assert model_arg == "black-forest-labs/flux-dev-lora"
        assert kwargs["input"]["hf_lora"] == "owner/flux-whale-lora"
        assert kwargs["input"]["lora_scale"] == 0.8

    @pytest.mark.asyncio
    async def test_flux_huggingface_import_passes_hf_lora(self, service):
        await service.generate_image_with_lora(
            prompt="p",
            lora_weights_url="fofr/flux-80s-cyberpunk",
            model_type="flux",
            replicate_model_version=None,
        )

        kwargs = service._client.run.call_args.kwargs
        assert kwargs["input"]["hf_lora"] == "fofr/flux-80s-cyberpunk"

    @pytest.mark.asyncio
    async def test_sdxl_trained_on_replicate_runs_version_directly(self, service):
        await service.generate_image_with_lora(
            prompt="p",
            lora_weights_url="https://replicate.delivery/weights.tar",
            model_type="sdxl",
            replicate_model_version="owner/sdxl-whale:cafebabe",
        )

        model_arg = service._client.run.call_args.args[0]
        kwargs = service._client.run.call_args.kwargs
        assert model_arg == "owner/sdxl-whale:cafebabe"
        assert "lora_url" not in kwargs["input"]
        assert "hf_lora" not in kwargs["input"]

    @pytest.mark.asyncio
    async def test_sdxl_import_passes_lora_url(self, service):
        await service.generate_image_with_lora(
            prompt="p",
            lora_weights_url="https://storage.example.com/lora.safetensors",
            model_type="sdxl",
            replicate_model_version=None,
        )

        kwargs = service._client.run.call_args.kwargs
        assert kwargs["input"]["lora_url"] == (
            "https://storage.example.com/lora.safetensors"
        )

    @pytest.mark.asyncio
    async def test_sdxl_lora_failure_propagates_instead_of_falling_back(self, service):
        """A failing LoRA run must not silently re-run without the LoRA."""
        service._client.run.side_effect = RuntimeError("bad weights")

        with pytest.raises(ModelInferenceError):
            await service.generate_image_with_lora(
                prompt="p",
                lora_weights_url="https://storage.example.com/lora.safetensors",
                model_type="sdxl",
            )

        assert service._client.run.call_count == 1

    @pytest.mark.asyncio
    async def test_missing_version_and_weights_is_rejected(self, service):
        with pytest.raises(ModelInferenceError):
            await service.generate_image_with_lora(
                prompt="p", lora_weights_url="", model_type="sdxl"
            )
        service._client.run.assert_not_called()
