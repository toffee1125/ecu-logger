"""Profile ECU: plik JSON = jeden sterownik (protokół, adresy CAN, lista parametrów).

Nowy sterownik dodaje się, wrzucając plik .json do folderu profili użytkownika
(przycisk "Folder profili" w programie). Można też zaimportować plik parametrów w formacie VW_Flash (.csv).
"""
from __future__ import annotations

import csv
import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

from .expr import Formula

BUILTIN = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent)) / "ecu_logger" / "profiles"
if not BUILTIN.exists():
    BUILTIN = Path(__file__).resolve().parent / "profiles"

PROTOCOLS = {
    # protokół: (bajt usługi, bajt odpowiedzi pozytywnej, długość identyfikatora w bajtach, max id w zapytaniu)
    "uds22": (0x22, 0x62, 2, 8),
    "obd01": (0x01, 0x41, 1, 6),
}


def user_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    p = Path(base) / "ECU Logger"
    (p / "profiles").mkdir(parents=True, exist_ok=True)
    return p


@dataclass
class Channel:
    name: str
    unit: str
    id: str = ""            # DID/PID hex, puste = kanał wyliczany z innych
    length: int = 1
    signed: bool = False
    formula: str = "x"
    var: str = ""           # nazwa zmiennej dla wzorów innych kanałów
    default: bool = False
    group: str = ""
    fn: Formula | None = field(default=None, repr=False)

    @property
    def computed(self) -> bool:
        return not self.id

    @property
    def key(self) -> str:
        return self.name


@dataclass
class Profile:
    file: Path
    name: str
    protocol: str
    txid: int
    rxid: int
    channels: list[Channel]
    max_per_request: int = 0
    description: str = ""
    source: str = ""

    @property
    def id(self) -> str:
        return self.file.stem

    def by_name(self, name: str) -> Channel | None:
        return next((c for c in self.channels if c.name == name), None)


def _int(v) -> int:
    return int(v, 0) if isinstance(v, str) else int(v)


def load(path: str | Path) -> Profile:
    path = Path(path)
    d = json.loads(path.read_text(encoding="utf-8"))
    proto = d.get("protocol", "uds22")
    if proto not in PROTOCOLS:
        raise ValueError(f"{path.name}: nieznany protokół {proto} (dostępne: {', '.join(PROTOCOLS)})")
    chans = []
    for c in d["channels"]:
        ch = Channel(
            name=c["name"], unit=c.get("unit", ""), id=str(c.get("id", "")).upper().replace("0X", ""),
            length=int(c.get("length", 1)), signed=bool(c.get("signed", False)), formula=c.get("formula", "x"),
            var=c.get("var", ""), default=bool(c.get("default", False)), group=c.get("group", ""),
        )
        ch.fn = Formula(ch.formula)
        if ch.id:
            ch.id = ch.id.zfill(PROTOCOLS[proto][2] * 2)
        chans.append(ch)
    names = [c.name for c in chans]
    if len(set(names)) != len(names):
        raise ValueError(f"{path.name}: powtórzone nazwy parametrów")
    return Profile(
        file=path, name=d.get("name", path.stem), protocol=proto, txid=_int(d.get("txid", "0x7E0")),
        rxid=_int(d.get("rxid", "0x7E8")), channels=chans,
        max_per_request=int(d.get("max_per_request", PROTOCOLS[proto][3])),
        description=d.get("description", ""), source=d.get("source", ""),
    )


def list_profiles() -> list[Profile]:
    out, errors = [], []
    for folder in (BUILTIN, user_dir() / "profiles"):
        for f in sorted(folder.glob("*.json")):
            try:
                out.append(load(f))
            except Exception as e:  # noqa: BLE001
                errors.append(f"{f.name}: {e}")
    list_profiles.errors = errors
    return out


def import_vwflash_csv(csv_path: str | Path, name: str, out_dir: Path | None = None) -> Path:
    """Zamienia plik parametrów VW_Flash (parameters_22*.csv) na profil JSON (UDS 0x22, 7E0/7E8)."""
    chans = []
    with open(csv_path, encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            if r.get("Enabled", "TRUE").strip().upper() == "FALSE":
                continue
            addr = r["Address"].strip().lower()
            virtual = addr in ("0xffff", "ffff")
            chans.append({
                "name": r["Name"].strip(), "unit": r.get("Unit", "").strip(),
                "id": "" if virtual else addr.replace("0x", "").upper(),
                "length": int(r.get("Length") or 1), "signed": r.get("Signed", "").strip().upper() == "TRUE",
                "formula": r.get("Equation", "x").strip() or "x", "var": (r.get("Assign To") or "").strip(),
                "default": True,
            })
    prof = {"name": name, "protocol": "uds22", "txid": "0x7E0", "rxid": "0x7E8", "max_per_request": 8,
            "source": f"import z {Path(csv_path).name} (format VW_Flash)", "channels": chans}
    out_dir = out_dir or user_dir() / "profiles"
    fn = out_dir / (re.sub(r"[^A-Za-z0-9_.-]+", "_", name).strip("_") + ".json")
    fn.write_text(json.dumps(prof, indent=1, ensure_ascii=False), encoding="utf-8")
    load(fn)  # walidacja
    return fn
