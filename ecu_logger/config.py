from __future__ import annotations

import json
from pathlib import Path

from .profiles import user_dir

DEFAULTS = {"lang": "pl", "interface": "J2534", "j2534_dll": "", "csv_dir": str(Path.home() / "Documents" / "ECU Logger"),
            "csv_style": "pl", "max_hz": 50, "profile": "vag_simos18_uds22", "selected": {}}


def path() -> Path:
    return user_dir() / "config.json"


def load() -> dict:
    cfg = dict(DEFAULTS)
    try:
        cfg.update(json.loads(path().read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    return cfg


def save(cfg: dict) -> None:
    path().write_text(json.dumps(cfg, indent=1, ensure_ascii=False), encoding="utf-8")
