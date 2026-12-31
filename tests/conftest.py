"""Tests require local dependencies only, never credentials or network."""
import os
from pathlib import Path
import sys

import pytest

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.staging import staging


@pytest.fixture
def work():
    with staging() as path:
        yield path


@pytest.fixture
def clean_env():
    env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR", "SystemDrive", "PATH", "LANG")
           if k in os.environ}
    return {**env, "TICKETGUARD_TRACE": "offline", "PYTHONDONTWRITEBYTECODE": "1",
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1", "CUDA_VISIBLE_DEVICES": "-1"}
