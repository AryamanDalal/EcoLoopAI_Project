"""PostgREST-backed implementations of the repository interfaces.

Every class here takes an optional Supabase `client` (defaulting to the
service-role client in app/db/session.py) so tests can inject a fake.
Single-row lookups use `.maybe_single()`: in postgrest 2.24 its `execute()`
returns None (not a response with empty data) when no row matches, so callers
guard with `if response is None or not response.data`.
"""

from .sb_contact_messages_repo import SupabaseContactMessagesRepository
from .sb_generated_images_repo import SupabaseGeneratedImagesRepository
from .sb_images_repo import SupabaseImagesRepository
from .sb_lora_models_repo import SupabaseLoraModelsRepository
from .sb_prompts_repo import SupabasePromptsRepository
from .sb_ratings_repo import SupabaseRatingsRepository
from .sb_training_images_repo import SupabaseTrainingImagesRepository
from .sb_training_jobs_repo import SupabaseTrainingJobsRepository
from .sb_uploaded_images_repo import SupabaseUploadedImagesRepository
from .sb_whale_species_repo import SupabaseWhaleSpeciesRepository

__all__ = [
    "SupabaseContactMessagesRepository",
    "SupabaseGeneratedImagesRepository",
    "SupabaseImagesRepository",
    "SupabaseLoraModelsRepository",
    "SupabasePromptsRepository",
    "SupabaseRatingsRepository",
    "SupabaseTrainingImagesRepository",
    "SupabaseTrainingJobsRepository",
    "SupabaseUploadedImagesRepository",
    "SupabaseWhaleSpeciesRepository",
]
