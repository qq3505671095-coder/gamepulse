from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
REPORTS_DIR = ROOT / "reports"
DOCS_DIR = ROOT / "docs"
CONFIG_PATH = ROOT / "config.json"
DB_PATH = DATA_DIR / "gamepulse.db"


def ensure_dirs() -> None:
    for directory in (DATA_DIR, REPORTS_DIR, DOCS_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def load_config() -> dict[str, Any]:
    with CONFIG_PATH.open("r", encoding="utf-8") as file:
        return json.load(file)
