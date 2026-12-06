"""Import parametrów UDS 0x22 (Measurement Values / Messwerte) z pliku PDX (ODX 2.x) do profilu JSON.

Plik PDX dostarcza użytkownik (np. z oprogramowania diagnostycznego do swojego auta). Program nie zawiera
żadnych danych z PDX - wynikowy profil zapisuje się tylko lokalnie, w folderze profili użytkownika.
Działa dla PDX grupy VAG (Simos, MED/MG1, EDC...). Inne formaty mogą wymagać dopisania reguł.
"""
from __future__ import annotations

import json
import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

from .profiles import load, user_dir


def _strip_ns(root: ET.Element) -> ET.Element:
    for el in root.iter():
        if isinstance(el.tag, str) and "}" in el.tag:
            el.tag = el.tag.split("}", 1)[1]
    return root


def _load_layers(pdx: Path) -> dict[str, ET.Element]:
    """SHORT-NAME warstwy -> element warstwy (BASE-VARIANT, ECU-VARIANT, PROTOCOL, ...)."""
    layers = {}
    with zipfile.ZipFile(pdx) as z:
        for n in z.namelist():
            if not n.lower().endswith(".odx"):
                continue
            try:
                root = _strip_ns(ET.fromstring(z.read(n)))
            except ET.ParseError:
                continue
            for layer in root.iter():
                if layer.tag in ("BASE-VARIANT", "ECU-VARIANT", "PROTOCOL", "FUNCTIONAL-GROUP", "ECU-SHARED-DATA"):
                    sn = layer.findtext("SHORT-NAME")
                    if sn:
                        layers[sn] = layer
    return layers


class _Resolver:
    def __init__(self, layers):
        self.layers = layers
        self.ids = {ln: {el.get("ID"): el for el in l.iter() if el.get("ID")} for ln, l in layers.items()}
        self.dop_sn = {ln: {d.findtext("SHORT-NAME"): d for d in l.iter("DATA-OBJECT-PROP")} for ln, l in layers.items()}

    def ref(self, ref_el, layer):
        if ref_el is None:
            return None, layer
        doc = ref_el.get("DOCREF") or layer
        rid = ref_el.get("ID-REF")
        for ln in [doc, layer] + list(self.ids):
            el = self.ids.get(ln, {}).get(rid)
            if el is not None:
                return el, ln
        return None, layer

    def dop_by_sn(self, sn, layer):
        for ln in [layer] + list(self.dop_sn):
            el = self.dop_sn.get(ln, {}).get(sn)
            if el is not None:
                return el, ln
        return None, layer


def _dop_info(dop: ET.Element, layer: str, R: "_Resolver") -> tuple[str, int, str, str]:
    dtype = ""
    bits = 0
    dct = dop.find("DIAG-CODED-TYPE")
    if dct is not None:
        dtype = dct.get("BASE-DATA-TYPE", "")
        bl = dct.findtext("BIT-LENGTH")
        bits = int(bl) if bl and bl.isdigit() else 0
    formula = "x"
    num = [v.text for v in dop.findall(".//COMPU-RATIONAL-COEFFS/COMPU-NUMERATOR/V")]
    den = [v.text for v in dop.findall(".//COMPU-RATIONAL-COEFFS/COMPU-DENOMINATOR/V")]
    if len(num) >= 2:
        d = float(den[0]) if den else 1.0
        formula = f"({float(num[1])!r}*x+{float(num[0])!r})/{d!r}"
    unit_el, _ = R.ref(dop.find("UNIT-REF"), layer)
    unit = (unit_el.findtext("DISPLAY-NAME") or "") if unit_el is not None else ""
    return dtype, bits // 8, formula, unit


def import_pdx(pdx_path: str | Path, name: str, txid: str = "0x7E0", rxid: str = "0x7E8",
               out_dir: Path | None = None) -> tuple[Path, int]:
    layers = _load_layers(Path(pdx_path))
    if not layers:
        raise ValueError("W pliku nie ma danych ODX - czy to na pewno plik .pdx?")
    R = _Resolver(layers)

    def did_map(tags):
        m = {}
        for _ln, l in layers.items():
            if l.tag not in tags:
                continue
            for dop in l.iter("DATA-OBJECT-PROP"):
                i = (dop.get("ID") or "") + (dop.findtext("SHORT-NAME") or "")
                if not re.search(r"Meas.?Value|Messwert", i):
                    continue
                for sc in dop.iter("COMPU-SCALE"):
                    lo, vt = sc.findtext(".//LOWER-LIMIT"), sc.findtext(".//VT")
                    if lo and vt and lo.strip().isdigit():
                        m.setdefault(int(lo).to_bytes(2, "big").hex().upper(), vt.strip())
        return m

    did_key = did_map(("ECU-VARIANT",)) or did_map(("BASE-VARIANT", "ECU-SHARED-DATA", "FUNCTIONAL-GROUP", "PROTOCOL"))
    rows = {}
    for ln, l in sorted(layers.items(), key=lambda kv: kv[1].tag != "ECU-VARIANT"):
        for tr in l.iter("TABLE-ROW"):
            k = tr.findtext("KEY")
            if k:
                rows.setdefault(k.strip(), (tr, ln))
    chans, seen = [], set()
    for did, key in sorted(did_key.items()):
        if key not in rows:
            continue
        tr, ln = rows[key]
        st, sl = R.ref(tr.find("STRUCTURE-REF"), ln)
        if st is None:
            continue
        dop, dl = R.ref(st.find(".//PARAM/DOP-REF"), sl)
        if dop is None:
            dsn = st.find(".//PARAM/DOP-SNREF")
            if dsn is not None:
                dop, dl = R.dop_by_sn(dsn.get("SHORT-NAME"), sl)
        if dop is None:
            continue
        dtype, nbytes, formula, unit = _dop_info(dop, dl, R)
        if dtype not in ("A_INT32", "A_UINT32") or nbytes <= 0:
            continue
        nm = re.sub(r"\s+", " ", (tr.findtext("LONG-NAME") or key).strip())
        if nm in seen:
            nm = f"{nm} ({did})"
        seen.add(nm)
        chans.append({"name": nm, "unit": unit, "id": did, "length": nbytes, "signed": dtype == "A_INT32",
                      "formula": formula, "group": "PDX"})
    if not chans:
        raise ValueError("Nie znaleziono wartości pomiarowych UDS 0x22 w tym pliku PDX.")
    prof = {"name": name, "protocol": "uds22", "txid": txid, "rxid": rxid, "max_per_request": 8,
            "description": f"Profil prywatny z pliku {Path(pdx_path).name}. Nie udostępniaj go publicznie (dane producenta).",
            "source": f"import PDX: {Path(pdx_path).name}", "channels": chans}
    out_dir = out_dir or user_dir() / "profiles"
    fn = out_dir / ("pdx_" + re.sub(r"[^A-Za-z0-9_.-]+", "_", name).strip("_") + ".json")
    fn.write_text(json.dumps(prof, indent=1, ensure_ascii=False), encoding="utf-8")
    load(fn)
    return fn, len(chans)
