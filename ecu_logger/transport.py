"""Połączenie z autem: J2534 (Tactrix OpenPort i inne), USB-ISOTP (Macchina A0 / BridgeLEG), SocketCAN (Linux), symulator."""
from __future__ import annotations

import math
import random
import struct
import sys
import time


def j2534_devices() -> list[tuple[str, str]]:
    """Zainstalowane interfejsy J2534 z rejestru Windows: [(nazwa, ścieżka DLL)]."""
    if sys.platform != "win32":
        return []
    import winreg

    out = []
    for root in (r"SOFTWARE\WOW6432Node\PassThruSupport.04.04", r"SOFTWARE\PassThruSupport.04.04"):
        try:
            k = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, root)
        except OSError:
            continue
        i = 0
        while True:
            try:
                sub = winreg.EnumKey(k, i)
            except OSError:
                break
            i += 1
            try:
                sk = winreg.OpenKey(k, sub)
                name = winreg.QueryValueEx(sk, "Name")[0]
                dll = winreg.QueryValueEx(sk, "FunctionLibrary")[0]
                if (name, dll) not in out:
                    out.append((name, dll))
            except OSError:
                pass
    return out


def serial_ports() -> list[str]:
    try:
        from serial.tools import list_ports
    except ImportError:
        return []
    return [p.device for p in list_ports.comports()]


def interfaces() -> list[str]:
    out = ["J2534"]
    out += [f"USBISOTP_{p}" for p in serial_ports()]
    if sys.platform.startswith("linux"):
        out += ["SocketCAN_can0"]
    out.append("SYMULATOR")
    return out


class SimConnection:
    """Symulator ECU do testów bez auta: odpowiada na 0x22 i 0x01 wartościami 'jak z jazdy'."""

    def __init__(self, profile):
        self.p = profile
        self.t0 = time.time()
        self.last = b""
        self.lengths = {c.id: c.length for c in profile.channels if c.id}

    def open(self):
        pass

    def close(self):
        pass

    def send(self, data):
        self.last = bytes(data)

    def _raw(self, cid: str, ln: int) -> bytes:
        t = time.time() - self.t0
        ph = (math.sin(t / 3) + 1) / 2  # 0..1 jak przyspieszanie/hamowanie
        known = {
            "F40C": (900 + 5500 * ph) * 4, "0C": (900 + 5500 * ph) * 4, "0D": 30 + 100 * ph,
            "2033": (30 + 100 * ph) * 100, "39C0": (95 + 150 * ph) * 10, "39C1": (100 + 150 * ph) * 10,
            "13CA": 100 * 120.60176665439, "0B": 95 + 150 * ph, "33": 100, "2032": 50 + 700 * ph,
            "210F": 3, "1070": 100 * ph * 10.24, "437C": (30 + 350 * ph) * 10, "4380": (30 + 360 * ph) * 10,
        }
        v = known.get(cid)
        if v is None:
            v = (math.sin(t + int(cid, 16)) + 1) / 2 * (2 ** (8 * ln - 2)) + random.random() * 3
        v = int(v) & (2 ** (8 * ln) - 1)
        return v.to_bytes(ln, "big")

    def wait_frame(self, timeout=1):
        req = self.last
        svc = req[0]
        if svc not in (0x22, 0x01):
            return bytes([0x7F, svc, 0x11])
        idl = 2 if svc == 0x22 else 1
        resp = bytes([svc + 0x40])
        for i in range(1, len(req), idl):
            cid = req[i : i + idl].hex().upper()
            if cid not in self.lengths:
                continue
            resp += req[i : i + idl] + self._raw(cid, self.lengths[cid])
        time.sleep(0.004 + 0.001 * len(req))
        return resp if len(resp) > 1 else bytes([0x7F, svc, 0x31])


def open_connection(interface: str, profile, j2534_dll: str = ""):
    if interface == "SYMULATOR":
        return SimConnection(profile)
    if interface == "J2534":
        if not j2534_dll:
            raise RuntimeError("Nie wybrano interfejsu J2534 (sterownik nie jest zainstalowany?)")
        from .vendor.vwflash.j2534_connection import J2534Connection

        # STmin 0xF4 = 400 us - tak samo jak VW_Flash (350 us zaokrąglone w górę do setek us)
        try:
            return J2534Connection(windll=j2534_dll, rxid=profile.rxid, txid=profile.txid, st_min=0xF4)
        except OSError as e:
            if getattr(e, "winerror", None) == 193 or "193" in str(e):
                bits = 64 if struct.calcsize("P") == 8 else 32
                raise RuntimeError(f"Sterownik J2534 ma inną architekturę niż program ({bits}-bit). Większość sterowników "
                                   "(np. Tactrix op20pt32.dll) jest 32-bitowa - użyj 32-bitowej wersji programu.") from e
            raise
    if interface.startswith("USBISOTP_"):
        from .vendor.vwflash.usb_isotp_connection import USBISOTPConnection

        return USBISOTPConnection(interface_name=interface.split("_", 1)[1], rxid=profile.rxid, txid=profile.txid, tx_stmin=350)
    if interface.startswith("SocketCAN_"):
        from udsoncan.connections import IsoTPSocketConnection

        conn = IsoTPSocketConnection(interface.split("_", 1)[1], rxid=profile.rxid, txid=profile.txid, params={"tx_padding": 0x55})
        return conn
    raise ValueError(f"Nieznany interfejs {interface}")
