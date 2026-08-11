"""Loads configs/dataset_config.yaml and configs/model_config.yaml.

Kept independent of the FastAPI app so training scripts (which run outside
the web server) can use the same config without importing app.config.
"""

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

# backend/ml/config_loader.py -> repo_root/configs
_REPO_ROOT = Path(__file__).resolve().parents[2]
_CONFIGS_DIR = _REPO_ROOT / "configs"


@lru_cache
def load_model_config() -> dict[str, Any]:
    with open(_CONFIGS_DIR / "model_config.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


@lru_cache
def load_dataset_config() -> dict[str, Any]:
    with open(_CONFIGS_DIR / "dataset_config.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)
