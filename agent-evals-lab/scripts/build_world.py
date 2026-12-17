"""Build the fake store database from config.yaml (seeded: same result every time).

    uv run python scripts/build_world.py
"""

import datetime as dt
import json

from common.config import load_config, make_world, project_path
from mock_world.build import build_world

cfg = load_config()
w = cfg["world"]
summary = build_world(project_path(w["db_path"]), seed=w["seed"],
                      today=dt.date.fromisoformat(w["today"]),
                      n_customers=w["n_customers"], n_orders=w["n_orders"])
print(json.dumps(summary, indent=2))
print(f"World version: {make_world(cfg).version}  ->  {w['db_path']}")
