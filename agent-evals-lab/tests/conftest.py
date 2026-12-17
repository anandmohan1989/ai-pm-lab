import copy
import datetime as dt

import pytest

from common.config import load_config, project_path
from mock_world.build import build_world
from mock_world.world import ShopWorld


@pytest.fixture(scope="session")
def cfg(tmp_path_factory):
    """The real config, but with the world built into a temp folder and the free scripted model."""
    cfg = copy.deepcopy(load_config())
    db = tmp_path_factory.mktemp("world") / "shop.sqlite"
    w = cfg["world"]
    build_world(db, seed=w["seed"], today=dt.date.fromisoformat(w["today"]),
                n_customers=w["n_customers"], n_orders=w["n_orders"])
    w["db_path"] = str(db)
    w["help_center_path"] = str(project_path(w["help_center_path"]))
    cfg["agent"]["provider"] = "scripted"
    return cfg


@pytest.fixture
def world(cfg):
    w = cfg["world"]
    return ShopWorld(w["db_path"], w["help_center_path"], w["today"])


def find_order(world, where: str) -> dict:
    row = world.conn.execute(f"SELECT * FROM orders WHERE {where} ORDER BY order_id LIMIT 1").fetchone()
    assert row, f"no order matches {where}"
    return dict(row)
