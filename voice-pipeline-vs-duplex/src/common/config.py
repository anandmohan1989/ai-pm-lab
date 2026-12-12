"""Load config.yaml and .env from the project root."""
from __future__ import annotations

import copy
from pathlib import Path

import yaml
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def load_config(path: str | Path | None = None, overrides: list[str] | None = None) -> dict:
    """Read config.yaml (or `path`) and apply `key.sub=value` overrides.

    Overrides let one command test a variant, e.g.
    `pipeline.vad.end_of_turn_silence_ms=300`.
    """
    load_dotenv(PROJECT_ROOT / ".env")
    path = Path(path) if path else PROJECT_ROOT / "config.yaml"
    cfg = yaml.safe_load(path.read_text())
    for ov in overrides or []:
        key, _, raw = ov.partition("=")
        node = cfg
        *parents, leaf = key.split(".")
        for p in parents:
            node = node.setdefault(p, {})
        node[leaf] = yaml.safe_load(raw)
    return cfg


def resolve(path: str | Path) -> Path:
    """Project-relative path → absolute path."""
    p = Path(path)
    return p if p.is_absolute() else PROJECT_ROOT / p


def snapshot(cfg: dict) -> dict:
    return copy.deepcopy(cfg)
