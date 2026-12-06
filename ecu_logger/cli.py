"""Wiersz poleceń: python -m ecu_logger profiles | channels <profil> | log <profil> [...] | import-vwflash <csv> <nazwa>"""
from __future__ import annotations

import argparse
import time

from . import __version__, config
from .engine import LoggerEngine
from .profiles import import_vwflash_csv, list_profiles
from .transport import j2534_devices


def _profile(pid):
    for p in list_profiles():
        if p.id == pid:
            return p
    raise SystemExit(f"Nie ma profilu {pid}. Lista: python -m ecu_logger profiles")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="ecu_logger", description=f"ECU Logger {__version__}")
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("profiles", help="lista profili ECU")
    s = sp.add_parser("channels", help="parametry profilu"); s.add_argument("profile")
    sp.add_parser("devices", help="zainstalowane interfejsy J2534")
    s = sp.add_parser("log", help="logowanie")
    s.add_argument("profile"); s.add_argument("--channels", help="nazwy po przecinku (domyślnie: zaznaczone domyślnie)")
    s.add_argument("--interface", default=None, help="J2534, USBISOTP_COM5, SocketCAN_can0, SYMULATOR")
    s.add_argument("--dll", default=None, help="ścieżka DLL J2534"); s.add_argument("--out", default=None, help="folder na CSV")
    s.add_argument("--seconds", type=float, default=0, help="czas logowania (0 = do Ctrl+C)")
    s.add_argument("--csv-style", choices=["pl", "std"], default=None)
    s = sp.add_parser("import-vwflash", help="zrób profil z pliku parametrów VW_Flash (.csv)"); s.add_argument("csv"); s.add_argument("name")
    s = sp.add_parser("import-pdx", help="zrób prywatny profil z własnego pliku PDX (ODX)"); s.add_argument("pdx"); s.add_argument("name")
    a = ap.parse_args(argv)
    cfg = config.load()

    if a.cmd == "profiles":
        for p in list_profiles():
            print(f"{p.id:28} {p.protocol:6} {len(p.channels):4} param.  {p.name}")
        for e in getattr(list_profiles, "errors", []):
            print("BŁĄD", e)
    elif a.cmd == "channels":
        p = _profile(a.profile)
        for c in p.channels:
            print(f"{'*' if c.default else ' '} {c.name:28} {c.unit:8} {c.id or '(wyliczany)':10} {c.formula}")
    elif a.cmd == "devices":
        for n, d in j2534_devices() or [("(brak - tylko Windows z zainstalowanym sterownikiem)", "")]:
            print(n, d)
    elif a.cmd == "import-vwflash":
        print("Zapisano", import_vwflash_csv(a.csv, a.name))
    elif a.cmd == "import-pdx":
        from .pdx_import import import_pdx

        fn, n = import_pdx(a.pdx, a.name)
        print(f"Zapisano {fn} ({n} parametrów)")
    elif a.cmd == "log":
        p = _profile(a.profile)
        sel = [x.strip() for x in a.channels.split(",")] if a.channels else [c.name for c in p.channels if c.default]
        iface = a.interface or cfg["interface"]
        dll = a.dll or cfg["j2534_dll"] or next((d for _, d in j2534_devices()), "")
        eng = LoggerEngine(p, sel, iface, dll, a.out or cfg["csv_dir"], a.csv_style or cfg["csv_style"], float(cfg["max_hz"]))
        eng.start()
        t_end = time.time() + a.seconds if a.seconds else None
        names = []
        try:
            while True:
                if t_end and time.time() > t_end:
                    eng.stop()
                kind, data = eng.q.get()
                if kind == "started":
                    names = data
                    print("Loguję:", ", ".join(names))
                elif kind == "values":
                    t, vals = data
                    print(f"{t:7.2f}  " + "  ".join(f"{n}={vals[n]:.1f}" for n in names[:6] if vals.get(n) is not None), end="\r")
                elif kind in ("status", "warn", "error", "saved"):
                    print(f"\n[{kind}] {data}")
                elif kind == "rate":
                    pass
                elif kind == "stopped":
                    break
        except KeyboardInterrupt:
            eng.stop()
            while eng.q.get()[0] != "stopped":
                pass
