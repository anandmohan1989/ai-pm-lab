"""Load config.yaml and .env. Paths in the config are relative to the project folder."""

from pathlib import Path

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]


def load_config(path: Path | str = ROOT / "config.yaml") -> dict:
    load_dotenv(ROOT / ".env")  # keys, if a .env file exists; never stored in the config
    return yaml.safe_load(Path(path).read_text())


def project_path(rel: str) -> Path:
    return ROOT / rel


def make_world(cfg: dict):
    """A fresh copy of the store for one conversation."""
    from mock_world.world import ShopWorld
    w = cfg["world"]
    return ShopWorld(project_path(w["db_path"]), project_path(w["help_center_path"]), w["today"])
