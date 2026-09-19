"""Domain models: one Pydantic schema triple per table (see custom_models.py).

Importing this package also resolves the forward references between tables:
the model modules only import each other under TYPE_CHECKING to avoid import
cycles, so the `model_rebuild()` calls at the bottom are what make the
relationship fields (Images.whale_specy, Prompts.whale_specy, ...) usable.
"""

from .enum_types import PublicImageStatusEnum

from .custom_models import CustomModel, CustomModelInsert, CustomModelUpdate

from .whale_species_model import WhaleSpecies, WhaleSpeciesInsert, WhaleSpeciesUpdate

from .images_model import Images, ImagesInsert, ImagesUpdate

from .generated_images_model import (
    GeneratedImages,
    GeneratedImagesInsert,
    GeneratedImagesUpdate,
)
from .prompts_model import Prompts, PromptsInsert, PromptsUpdate
from .ratings_model import Ratings, RatingsInsert, RatingsUpdate
from .uploaded_images_model import (
    UploadedImages,
    UploadedImagesInsert,
    UploadedImagesUpdate,
)
from .training_images_model import (
    TrainingImages,
    TrainingImagesInsert,
    TrainingImagesUpdate,
)

from .lora_models_model import (
    LoraModels,
    LoraModelsInsert,
    LoraModelsUpdate,
    LoraSourceType,
    LoraModelType,
)
from .training_jobs_model import (
    TrainingJobs,
    TrainingJobsInsert,
    TrainingJobsUpdate,
    TrainingJobStatus,
)

__all__ = [
    # Enums
    "PublicImageStatusEnum",
    # Base models
    "CustomModel",
    "CustomModelInsert",
    "CustomModelUpdate",
    # Main models
    "WhaleSpecies",
    "WhaleSpeciesInsert",
    "WhaleSpeciesUpdate",
    "Images",
    "ImagesInsert",
    "ImagesUpdate",
    "GeneratedImages",
    "GeneratedImagesInsert",
    "GeneratedImagesUpdate",
    "Prompts",
    "PromptsInsert",
    "PromptsUpdate",
    "Ratings",
    "RatingsInsert",
    "RatingsUpdate",
    "UploadedImages",
    "UploadedImagesInsert",
    "UploadedImagesUpdate",
    "TrainingImages",
    "TrainingImagesInsert",
    "TrainingImagesUpdate",
    # LoRA training
    "LoraModels",
    "LoraModelsInsert",
    "LoraModelsUpdate",
    "LoraSourceType",
    "LoraModelType",
    "TrainingJobs",
    "TrainingJobsInsert",
    "TrainingJobsUpdate",
    "TrainingJobStatus",
]

# Resolve the TYPE_CHECKING-only forward references now that every class exists.
WhaleSpecies.model_rebuild()
Images.model_rebuild()
UploadedImages.model_rebuild()
GeneratedImages.model_rebuild()
Prompts.model_rebuild()
Ratings.model_rebuild()
TrainingImages.model_rebuild()
LoraModels.model_rebuild()
TrainingJobs.model_rebuild()
