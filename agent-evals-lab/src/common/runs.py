"""Every run writes to runs/<timestamp>_<name>/ (git-ignored)."""

import datetime as dt
import json
from pathlib import Path

from common.config import project_path


def new_run_dir(name: str, runs_dir: str = "runs") -> Path:
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    path = project_path(runs_dir) / f"{stamp}_{name}"
    path.mkdir(parents=True, exist_ok=True)
    return path


def save_json(obj, path: Path) -> Path:
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False, default=str))
    return path


def append_jsonl(obj, path: Path) -> None:
    with path.open("a") as f:
        f.write(json.dumps(obj, ensure_ascii=False, default=str) + "\n")
