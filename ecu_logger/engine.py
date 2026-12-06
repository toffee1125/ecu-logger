"""Pętla logowania: pyta ECU o wybrane parametry, przelicza, zapisuje CSV i podaje wartości do okna."""
from __future__ import annotations

import queue
import threading
import time
from datetime import datetime
from pathlib import Path

from .profiles import PROTOCOLS, Channel, Profile
from .transport import open_connection


class LoggerEngine:
    def __init__(self, profile: Profile, selected: list[str], interface: str, j2534_dll: str = "",
                 csv_dir: str | Path | None = None, csv_style: str = "pl", max_hz: float = 50.0):
        self.p = profile
        self.interface = interface
        self.dll = j2534_dll
        self.csv_dir = Path(csv_dir) if csv_dir else None
        self.csv_style = csv_style  # "pl" = ; i przecinek dziesiętny (Excel PL), "std" = , i kropka
        self.min_period = 1.0 / max_hz if max_hz > 0 else 0
        self.q: queue.Queue = queue.Queue()
        self._stop = threading.Event()
        self.thread: threading.Thread | None = None
        self.csv_path: Path | None = None
        sel = set(selected)
        # kanały wyliczane potrzebują zmiennych z innych kanałów - dociągnij je (odczyt, nie w CSV jeśli niewybrane)
        need = {c.name for c in profile.channels if c.name in sel}
        changed = True
        while changed:
            changed = False
            for c in profile.channels:
                if c.name in need and c.fn:
                    for v in c.fn.names - {"x"}:
                        src = next((s for s in profile.channels if s.var == v), None)
                        if src and src.name not in need:
                            need.add(src.name)
                            changed = True
        self.read = [c for c in profile.channels if c.name in need and not c.computed]
        self.calc = [c for c in profile.channels if c.name in need and c.computed]
        self.shown = [c for c in profile.channels if c.name in sel]

    # ---- sterowanie ----
    def start(self):
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def stop(self):
        self._stop.set()

    def _msg(self, kind, data):
        self.q.put((kind, data))

    # ---- protokół ----
    def _request(self, conn, ids: list[str]) -> dict[str, bytes] | None:
        svc, pos, idl, _ = PROTOCOLS[self.p.protocol]
        conn.send(bytes([svc]) + b"".join(bytes.fromhex(i) for i in ids))
        deadline = time.time() + 1.0
        while True:
            resp = conn.wait_frame(timeout=1)
            if resp is None:
                raise TimeoutError("ECU nie odpowiada")
            # 7F xx 78 = "czekaj" - ECU jeszcze liczy
            if len(resp) >= 3 and resp[0] == 0x7F and resp[2] == 0x78 and time.time() < deadline:
                continue
            break
        if resp[0] != pos:
            return None
        lengths = {c.id: c.length for c in self.read}
        out, i = {}, 1
        while i + idl <= len(resp):
            cid = resp[i : i + idl].hex().upper()
            ln = lengths.get(cid)
            if ln is None:
                break
            out[cid] = resp[i + idl : i + idl + ln]
            i += idl + ln
        return out

    def _value(self, c: Channel, raw: bytes | None, env: dict) -> float | None:
        if not c.computed and raw is None:
            return None
        try:
            if raw is not None:
                env["x"] = int.from_bytes(raw, "big", signed=c.signed)
            v = c.fn(env)
        except (KeyError, ZeroDivisionError, ValueError, OverflowError, TypeError):
            return None
        if c.var:
            env[c.var] = v
        return v

    # ---- główna pętla ----
    def _run(self):
        conn = None
        f = None
        try:
            self._msg("status", f"Łączenie ({self.interface})…")
            conn = open_connection(self.interface, self.p, self.dll)
            conn.open()
            self._msg("status", "Sprawdzam, które parametry obsługuje ECU…")
            ok = []
            for c in self.read:
                if self._stop.is_set():
                    return
                try:
                    r = self._request(conn, [c.id])
                except TimeoutError:
                    r = None
                if r and len(r.get(c.id, b"")) == c.length:
                    ok.append(c)
                else:
                    self._msg("warn", f"ECU nie odpowiada na {c.name} ({c.id}) - pomijam")
            if not ok and self.read:
                raise RuntimeError("ECU nie odpowiada na żaden parametr. Sprawdź zapłon, interfejs i profil.")
            okn = {c.name for c in ok}
            self.shown = [c for c in self.shown if c.computed or c.name in okn]
            self.read = ok
            n = max(1, self.p.max_per_request)
            groups = [ok[i : i + n] for i in range(0, len(ok), n)]
            if self.csv_dir:
                self.csv_dir.mkdir(parents=True, exist_ok=True)
                self.csv_path = self.csv_dir / f"{self.p.id}_{datetime.now():%Y%m%d_%H%M%S}.csv"
                f = open(self.csv_path, "w", encoding="utf-8-sig", newline="")
                sep = ";" if self.csv_style == "pl" else ","
                f.write(sep.join(["Time"] + [f"{c.name} [{c.unit}]" if c.unit else c.name for c in self.shown]) + "\r\n")
            self._msg("started", [c.name for c in self.shown])
            t0 = time.time()
            env: dict = {}
            samples = 0
            last_rate = t0
            while not self._stop.is_set():
                ts = time.time()
                raw: dict[str, bytes] = {}
                for g in groups:
                    r = self._request(conn, [c.id for c in g])
                    if r:
                        raw.update(r)
                vals = {}
                for c in self.read:
                    vals[c.name] = self._value(c, raw.get(c.id), env)
                for c in self.calc:
                    vals[c.name] = self._value(c, None, env)
                t = ts - t0
                if f:
                    row = [f"{t:.3f}"] + ["" if vals.get(c.name) is None else f"{vals[c.name]:.3f}".rstrip("0").rstrip(".") for c in self.shown]
                    line = (";".join(row).replace(".", ",")) if self.csv_style == "pl" else ",".join(row)
                    f.write(line + "\r\n")
                samples += 1
                if ts - last_rate >= 1.0:
                    self._msg("rate", samples / (ts - last_rate))
                    samples, last_rate = 0, ts
                self._msg("values", (t, vals))
                dt = self.min_period - (time.time() - ts)
                if dt > 0:
                    time.sleep(dt)
        except Exception as e:  # noqa: BLE001
            self._msg("error", str(e) or repr(e))
        finally:
            if f:
                f.close()
                self._msg("saved", str(self.csv_path))
            if conn is not None:
                try:
                    conn.close()
                except Exception:  # noqa: BLE001
                    pass
            self._msg("stopped", None)
