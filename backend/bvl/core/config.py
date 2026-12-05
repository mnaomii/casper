"""Config loading (contract §15): repo root, .env, config/*.yaml."""
import os
from pathlib import Path

import yaml
from dotenv import load_dotenv


def repo_root() -> Path:
    env = os.environ.get("BVL_ROOT")
    return Path(env) if env else Path(__file__).resolve().parents[3]


def load_env(root: Path | None = None) -> dict:
    load_dotenv((root or repo_root()) / ".env", override=False)
    return {"BVL_TOKEN": os.environ.get("BVL_TOKEN"), "BVL_SALT": os.environ.get("BVL_SALT")}


def load_yaml(name: str, root: Path | None = None) -> dict:
    path = (root or repo_root()) / "config" / f"{name}.yaml"
    if not path.exists():
        return {}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}
