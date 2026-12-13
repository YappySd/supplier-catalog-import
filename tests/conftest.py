import copy
from pathlib import Path

import pytest

from catalog_import.config import load_config
from demo_site.server import serve_in_thread

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def demo_server():
    server, base = serve_in_thread(port=0)
    yield base
    server.shutdown()


@pytest.fixture
def demo_server_update():
    server, base = serve_in_thread(port=0, scenario="update")
    yield base
    server.shutdown()


def demo_config(name: str, base: str):
    cfg = load_config(ROOT / "configs" / name)
    cfg.source = copy.deepcopy(cfg.source)
    cfg.source["start_urls"] = [u.replace("http://127.0.0.1:8765", base) for u in cfg.source["start_urls"]]
    cfg.http.delay = 0
    return cfg


@pytest.fixture
def make_config():
    return demo_config
