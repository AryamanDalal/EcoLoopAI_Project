import pytest
from unittest.mock import AsyncMock
from app.services.images_service import ImagesService
from app.models import Images, WhaleSpecies, PublicImageStatusEnum


class TestImagesService:

    @pytest.fixture
    def mock_images_repo(self):
        """Mock images repository"""
        return AsyncMock()

    @pytest.fixture
    def mock_whale_species_repo(self):
        """Mock whale species repository"""
        return AsyncMock()

    @pytest.fixture
    def images_service(
        self, mock_images_repo, mock_whale_species_repo
    ) -> ImagesService:
        """Create ImagesService with mocked dependencies"""
        return ImagesService(
            repository=mock_images_repo, whale_species_repo=mock_whale_species_repo
        )

    @pytest.mark.asyncio
    async def test_get_images_by_species(
        self, images_service: ImagesService, mock_images_repo, sample_image
    ):
        """Test getting images by species ID"""
        # Setup
        expected_images = [Images.model_validate(sample_image)]
        mock_images_repo.get_images_for_species_id.return_value = expected_images

        # Execute
        result = await images_service.get_images_by_species(species_id=1)

        # Assert
        assert len(result) == len(expected_images)
        assert result[0].id == expected_images[0].id
        mock_images_repo.get_images_for_species_id.assert_called_once_with(
            1, None, 20, 0
        )

    @pytest.mark.asyncio
    async def test_get_images_for_species_name(
        self,
        images_service: ImagesService,
        mock_images_repo,
        mock_whale_species_repo,
        sample_image,
        sample_whale_species,
    ):
        """Test getting images for a species by common name"""
        # Setup
        species = WhaleSpecies.model_validate(sample_whale_species)
        expected_images = [Images.model_validate(sample_image)]

        mock_whale_species_repo.get_by_name.return_value = species
        mock_images_repo.get_images_for_species_id.return_value = expected_images

        # Execute
        amount = 2
        result = await images_service.get_images_for_species_name(
            "Humpback Whale", amount=amount
        )

        # Assert
        if len(expected_images) < amount:
            assert len(result) == len(expected_images)
        else:
            assert len(result) == amount
        assert result[0].id == expected_images[0].id
        mock_whale_species_repo.get_by_name.assert_called_once_with("Humpback Whale")
        mock_images_repo.get_images_for_species_id.assert_called_once_with(
            species.id, PublicImageStatusEnum.APPROVED, 2, 0
        )
