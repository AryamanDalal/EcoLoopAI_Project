"""Image lookups by species for the gallery and species pages.

Only ``APPROVED`` images are returned by default; callers may widen the status
filter explicitly.
"""

from typing import List, Optional

from app.models import Images, PublicImageStatusEnum, WhaleSpecies
from app.db.supabase import (
    SupabaseImagesRepository as ImagesRepo,
    SupabaseWhaleSpeciesRepository as WhaleSpeciesRepo,
)


class ImagesService:
    """Read-side queries over the ``images`` table."""

    def __init__(
        self,
        repository: Optional[ImagesRepo] = None,
        whale_species_repo: Optional[WhaleSpeciesRepo] = None,
    ):
        self.repository = repository or ImagesRepo()
        self.whale_species_repo = whale_species_repo or WhaleSpeciesRepo()

    async def get_images_by_species(
        self,
        species_id: int,
        status: Optional[PublicImageStatusEnum] = None,
        limit: int = 20,
        offset: int = 0,
    ) -> List[Images]:
        """Get images filtered by species and optional status"""
        images = await self.repository.get_images_for_species_id(
            species_id, status, limit, offset
        )
        return images if images else []

    async def get_images_for_species_name(
        self,
        common_name: str,
        amount: int = 4,
        statuses: Optional[list[PublicImageStatusEnum]] = None,
    ) -> List[Images]:
        """Get images for a specific whale species by common name"""
        species = await self.whale_species_repo.get_by_name(common_name)

        if species and isinstance(species, WhaleSpecies):
            images = await self.get_images_by_species(
                species.id,
                status=statuses or PublicImageStatusEnum.APPROVED,
                limit=amount,
            )
            return images

        return []
