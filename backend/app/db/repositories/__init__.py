"""Abstract repository interfaces (ABCs) for the domain tables.

Services depend on these interfaces; app/db/supabase/ provides the PostgREST
implementations. Keeping the contract here lets tests substitute fakes and
keeps a future non-Supabase backend possible.
"""

from app.db.repositories.generated_images_repo import GeneratedImagesRepository
from app.db.repositories.images_repo import ImagesRepository
from app.db.repositories.lora_models_repo import LoraModelsRepository
from app.db.repositories.prompts_repo import PromptsRepository
from app.db.repositories.ratings_repo import RatingsRepository
from app.db.repositories.training_jobs_repo import TrainingJobsRepository
from app.db.repositories.uploaded_images_repo import UploadedImagesRepository
from app.db.repositories.whale_species_repo import WhaleSpeciesRepository

__all__ = [
    "GeneratedImagesRepository",
    "ImagesRepository",
    "LoraModelsRepository",
    "PromptsRepository",
    "RatingsRepository",
    "TrainingJobsRepository",
    "UploadedImagesRepository",
    "WhaleSpeciesRepository",
]
