"""Shared pytest fixtures."""
from pathlib import Path

import pytest


SAMPLE_DIR = Path(__file__).parent / "fixtures" / "sample_codebase"


@pytest.fixture
def sample_codebase_path() -> Path:
    return SAMPLE_DIR


@pytest.fixture
def sample_auth_path() -> Path:
    return SAMPLE_DIR / "auth.py"


@pytest.fixture
def sample_api_path() -> Path:
    return SAMPLE_DIR / "api.py"


@pytest.fixture
def sample_models_path() -> Path:
    return SAMPLE_DIR / "models.py"
