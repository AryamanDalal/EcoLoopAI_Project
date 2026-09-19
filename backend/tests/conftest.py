"""Shared pytest fixtures: a Supabase-mocked FastAPI client and sample rows."""

import os

# Must run before anything imports app.*: Settings() picks .env.test only when
# TESTING=true is in the environment at import time, so a bare `pytest` would
# otherwise load the developer's real .env.
os.environ.setdefault("TESTING", "true")

from datetime import datetime  # noqa: E402
from unittest.mock import MagicMock  # noqa: E402
from uuid import UUID  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db.session import supabase_session  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture
def mock_supabase_client():
    """supabase mock client"""
    mock_client = MagicMock()

    # Mock table() chain
    mock_table = MagicMock()
    mock_client.table.return_value = mock_table
    mock_table.select.return_value = mock_table
    mock_table.insert.return_value = mock_table
    mock_table.update.return_value = mock_table
    mock_table.delete.return_value = mock_table
    mock_table.eq.return_value = mock_table
    mock_table.execute.return_value = MagicMock(data=[])

    # Mock storage
    mock_storage = MagicMock()
    mock_client.storage = mock_storage

    return mock_client


@pytest.fixture
def client(mock_supabase_client, monkeypatch):
    """FastAPI test client with mocked Supabase"""
    monkeypatch.setattr(supabase_session, "get_client", lambda: mock_supabase_client)
    return TestClient(app)


@pytest.fixture
def sample_whale_species():
    """Sample whale species data row"""
    return {
        "id": 1,
        "scientific_name": "Megaptera novaeangliae",
        "common_name": "Humpback Whale",
        "family": "Balaenopteridae",
        "genus": "Megaptera",
        "description": "Large baleen whale known for complex songs and acrobatic breaching behavior",
        "characteristics": {
            "diet": "Krill, small fish",
            "length": "12-16 meters",
            "weight": "25-30 tonnes",
            "conservation_status": "Least Concern",
            "distinctive_features": [
                "Long pectoral fins",
                "Knobby head",
                "Black and white tail flukes",
            ],
        },
        "created_at": datetime(2025, 1, 1, 0, 0, 0),
        "updated_at": datetime(2025, 1, 1, 0, 0, 0),
        "deleted_at": None,
    }


@pytest.fixture
def sample_image():
    """Sample image data for testing"""
    return {
        "id": UUID("50336359-53fa-4443-9601-fb5db5106203", version=4),
        "image_type": "generated",
        "file_path": "https://storage.example.com/Images/generated/72ebcdd5-6e6e-4323-b3eb-20f373db49d0.jpg",
        "file_size_bytes": 204800,
        "file_format": "jpg",
        "width": 1024,
        "height": 768,
        "user_id": UUID("d49e599f-9522-4283-bba4-54accd757264", version=4),
        "species_id": 1,
        "status": "pending_clip",
        "clip_score": None,
        "clip_model_version": None,
        "clip_scored_at": None,
        "average_human_rating": None,
        "total_ratings": 0,
        "composite_score": None,
        "approved_for_training": False,
        "approved_by": None,
        "approved_at": None,
        "created_at": datetime(2025, 1, 1, 0, 0, 0),
        "updated_at": datetime(2025, 1, 1, 0, 0, 0),
        "deleted_at": None,
    }


@pytest.fixture
def sample_generated_image():
    """Sample generated image data for testing"""
    return {
        "image_id": UUID("50336359-53fa-4443-9601-fb5db5106203", version=4),
        "generation_batch_id": UUID("10f2aa3b-02b1-44f6-832f-97151d77f5cd", version=4),
        "prompt_id": UUID("6b961515-972a-4729-b54d-619abfcc3c30", version=4),
        "model_checkpoint_id": None,
        "seed": None,
        "inference_steps": None,
        "guidance_scale": None,
        "generation_parameters": {},
        "created_at": datetime(2025, 1, 1, 0, 0, 0),
    }


@pytest.fixture
def sample_user():
    """Sample user data for testing"""
    return {
        "id": UUID("d49e599f-9522-4283-bba4-54accd757264", version=4),
        "anonymous_identifier": None,
        "username": "testman",
        "role": "authenticated",
        "organization": None,
        "bio": None,
        "created_at": datetime(2025, 1, 1, 0, 0, 0),
        "updated_at": datetime(2025, 1, 1, 0, 0, 0),
        "last_login": None,
    }


@pytest.fixture
def sample_prompt():
    """Sample prompt data for testing"""
    return {
        "id": UUID("6b961515-972a-4729-b54d-619abfcc3c30", version=4),
        "user_id": UUID("d49e599f-9522-4283-bba4-54accd757264", version=4),
        "is_freeform": True,
        "selected_tags": None,
        "freeform_text": "humpback whale photo (Humpback Whale)",
        "final_prompt": "humpback whale photo (Humpback Whale)",
        "species_id": 1,
        "created_at": datetime(2025, 1, 1, 0, 0, 0),
    }
