"""Okno programu: wybór ECU i parametrów, start/stop, wartości na żywo, zapis CSV."""
from __future__ import annotations

import os
import queue
import subprocess
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from . import APP_NAME, AUTHOR, __version__, config
from .engine import LoggerEngine
from .profiles import import_vwflash_csv, list_profiles, user_dir
from .transport import interfaces, j2534_devices

TEXT = {
    "pl": {
        "profile": "Sterownik (profil):", "iface": "Interfejs:", "device": "Urządzenie J2534:", "folder": "Folder logów:",
        "csv": "Format CSV:", "csv_pl": "Excel PL (;  0,5)", "csv_std": "standard (,  0.5)", "params": "Parametry",
        "search": "Szukaj:", "defaults": "Domyślne", "all": "Wszystkie", "none": "Żadne", "start": "▶  START",
        "stop": "■  STOP", "live": "Wartości na żywo", "name": "Parametr", "value": "Wartość", "unit": "Jedn.",
        "ready": "Gotowy. Zapłon ON, wybierz parametry i naciśnij START.", "no_sel": "Zaznacz przynajmniej jeden parametr.",
        "saved": "Zapisano log: ", "open_folder": "Otwórz folder logów", "profiles_dir": "Folder profili",
        "import": "Importuj listę VW_Flash…", "import_pdx": "Importuj PDX…", "import_name": "Nazwa nowego profilu:", "rate": "odczytów/s",
        "no_dev": "(nie znaleziono - zainstaluj sterownik)", "lang": "English", "selected": "zaznaczono",
        "about": "Logger danych ECU przez OBD. Darmowy, open source.",
    },
    "en": {
        "profile": "ECU (profile):", "iface": "Interface:", "device": "J2534 device:", "folder": "Log folder:",
        "csv": "CSV format:", "csv_pl": "Excel EU (;  0,5)", "csv_std": "standard (,  0.5)", "params": "Parameters",
        "search": "Search:", "defaults": "Defaults", "all": "All", "none": "None", "start": "▶  START",
        "stop": "■  STOP", "live": "Live values", "name": "Parameter", "value": "Value", "unit": "Unit",
        "ready": "Ready. Ignition ON, pick parameters and press START.", "no_sel": "Select at least one parameter.",
        "saved": "Log saved: ", "open_folder": "Open log folder", "profiles_dir": "Profiles folder",
        "import": "Import VW_Flash list…", "import_pdx": "Import PDX…", "import_name": "New profile name:", "rate": "reads/s",
        "no_dev": "(none found - install the driver)", "lang": "Polski", "selected": "selected",
        "about": "ECU data logger over OBD. Free and open source.",
    },
}

ON, OFF = "[x]", "[  ]"


def _open(path):
    if sys.platform == "win32":
        os.startfile(path)  # noqa: S606
    else:
        subprocess.Popen(["xdg-open" if sys.platform.startswith("linux") else "open", str(path)])


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.cfg = config.load()
        self.T = TEXT.get(self.cfg.get("lang", "pl"), TEXT["pl"])
        self.title(f"{APP_NAME} {__version__}  |  {AUTHOR}")
        self.geometry("1100x700")
        self.minsize(900, 550)
        self.engine: LoggerEngine | None = None
        self.profiles = list_profiles()
        self.sel: set[str] = set()
        self.rows: dict[str, str] = {}
        self._build()
        self._load_profile()
        self.after(50, self._poll)
        self.protocol("WM_DELETE_WINDOW", self._close)

    # ---------- budowa okna ----------
    def _build(self):
        T = self.T
        top = ttk.Frame(self, padding=6)
        top.pack(fill="x")
        ttk.Label(top, text=T["profile"]).grid(row=0, column=0, sticky="w")
        self.v_prof = tk.StringVar()
        names = [p.name for p in self.profiles]
        self.cb_prof = ttk.Combobox(top, textvariable=self.v_prof, values=names, state="readonly", width=60)
        self.cb_prof.grid(row=0, column=1, columnspan=3, sticky="w", padx=4)
        cur = next((p.name for p in self.profiles if p.id == self.cfg["profile"]), names[0] if names else "")
        self.v_prof.set(cur)
        self.cb_prof.bind("<<ComboboxSelected>>", lambda e: self._load_profile())
        ttk.Button(top, text=T["lang"], command=self._toggle_lang).grid(row=0, column=5, sticky="e")

        ttk.Label(top, text=T["iface"]).grid(row=1, column=0, sticky="w")
        self.v_iface = tk.StringVar(value=self.cfg["interface"])
        ifs = interfaces()
        if self.cfg["interface"] not in ifs:
            self.v_iface.set(ifs[0])
        cb = ttk.Combobox(top, textvariable=self.v_iface, values=ifs, state="readonly", width=20)
        cb.grid(row=1, column=1, sticky="w", padx=4)
        cb.bind("<<ComboboxSelected>>", lambda e: self._iface_changed())
        ttk.Label(top, text=T["device"]).grid(row=1, column=2, sticky="e")
        self.devs = j2534_devices()
        self.v_dev = tk.StringVar()
        dnames = [n for n, _ in self.devs] or [T["no_dev"]]
        self.cb_dev = ttk.Combobox(top, textvariable=self.v_dev, values=dnames, state="readonly", width=40)
        self.cb_dev.grid(row=1, column=3, sticky="w", padx=4)
        saved = next((n for n, d in self.devs if d == self.cfg.get("j2534_dll")), None)
        self.v_dev.set(saved or dnames[0])

        ttk.Label(top, text=T["folder"]).grid(row=2, column=0, sticky="w")
        self.v_dir = tk.StringVar(value=self.cfg["csv_dir"])
        ttk.Entry(top, textvariable=self.v_dir, width=60).grid(row=2, column=1, columnspan=2, sticky="we", padx=4)
        ttk.Button(top, text="…", width=3, command=self._pick_dir).grid(row=2, column=3, sticky="w")
        ttk.Label(top, text=T["csv"]).grid(row=3, column=0, sticky="w")
        self.v_csv = tk.StringVar(value=self.cfg["csv_style"])
        f = ttk.Frame(top)
        f.grid(row=3, column=1, columnspan=3, sticky="w")
        ttk.Radiobutton(f, text=T["csv_pl"], variable=self.v_csv, value="pl").pack(side="left", padx=4)
        ttk.Radiobutton(f, text=T["csv_std"], variable=self.v_csv, value="std").pack(side="left", padx=4)
        top.columnconfigure(4, weight=1)

        pw = ttk.PanedWindow(self, orient="horizontal")
        pw.pack(fill="both", expand=True, padx=6)
        left = ttk.LabelFrame(pw, text=T["params"], padding=4)
        right = ttk.LabelFrame(pw, text=T["live"], padding=4)
        pw.add(left, weight=1)
        pw.add(right, weight=1)

        bar = ttk.Frame(left)
        bar.pack(fill="x")
        ttk.Label(bar, text=T["search"]).pack(side="left")
        self.v_q = tk.StringVar()
        self.v_q.trace_add("write", lambda *a: self._fill_params())
        ttk.Entry(bar, textvariable=self.v_q, width=18).pack(side="left", padx=4)
        for k, fn in (("defaults", self._sel_defaults), ("all", self._sel_all), ("none", self._sel_none)):
            ttk.Button(bar, text=T[k], command=fn).pack(side="left", padx=2)
        self.lbl_count = ttk.Label(left, foreground="#666")
        self.lbl_count.pack(anchor="w")
        self.tv_p = ttk.Treeview(left, columns=("unit", "id"), show="tree headings", selectmode="none")
        self.tv_p.heading("#0", text=T["name"])
        self.tv_p.heading("unit", text=T["unit"])
        self.tv_p.heading("id", text="ID")
        self.tv_p.column("#0", width=280)
        self.tv_p.column("unit", width=60)
        self.tv_p.column("id", width=60)
        sb = ttk.Scrollbar(left, command=self.tv_p.yview)
        self.tv_p.configure(yscrollcommand=sb.set)
        self.tv_p.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tv_p.bind("<Button-1>", self._toggle)
        self.tv_p.bind("<space>", self._toggle)

        self.tv_v = ttk.Treeview(right, columns=("value", "unit"), show="headings")
        self.tv_v.heading("value", text=T["value"])
        self.tv_v.heading("unit", text=T["unit"])
        self.tv_v["columns"] = ("name", "value", "unit")
        self.tv_v.heading("name", text=T["name"])
        self.tv_v.heading("value", text=T["value"])
        self.tv_v.heading("unit", text=T["unit"])
        self.tv_v.column("name", width=240)
        self.tv_v.column("value", width=100, anchor="e")
        self.tv_v.column("unit", width=60)
        style = ttk.Style(self)
        style.configure("Big.Treeview", font=("Segoe UI", 12), rowheight=26)
        self.tv_v.configure(style="Big.Treeview")
        self.tv_v.pack(fill="both", expand=True)

        bottom = ttk.Frame(self, padding=6)
        bottom.pack(fill="x")
        self.btn = tk.Button(bottom, text=T["start"], width=14, font=("Segoe UI", 12, "bold"), bg="#2e7d32", fg="white",
                             command=self._start_stop)
        self.btn.pack(side="left")
        ttk.Button(bottom, text=T["open_folder"], command=lambda: _open(self._csv_dir())).pack(side="left", padx=6)
        ttk.Button(bottom, text=T["profiles_dir"], command=lambda: _open(user_dir() / "profiles")).pack(side="left")
        ttk.Button(bottom, text=T["import"], command=self._import).pack(side="left", padx=6)
        ttk.Button(bottom, text=T["import_pdx"], command=self._import_pdx).pack(side="left")
        self.v_status = tk.StringVar(value=T["ready"])
        ttk.Label(bottom, textvariable=self.v_status, foreground="#333").pack(side="left", padx=10)
        ttk.Label(bottom, text=f"Pomysł: {AUTHOR}" if self.cfg.get("lang", "pl") == "pl" else f"Idea: {AUTHOR}",
                  foreground="#888").pack(side="right", padx=8)
        self.v_rate = tk.StringVar()
        ttk.Label(bottom, textvariable=self.v_rate, foreground="#666").pack(side="right")
        self._iface_changed()

    # ---------- profil i wybór ----------
    def _profile(self):
        return next((p for p in self.profiles if p.name == self.v_prof.get()), self.profiles[0])

    def _load_profile(self):
        p = self._profile()
        saved = self.cfg.get("selected", {}).get(p.id)
        self.sel = set(saved) if saved is not None else {c.name for c in p.channels if c.default}
        self.sel &= {c.name for c in p.channels}
        self._fill_params()
        self.v_status.set(p.description or self.T["ready"])

    def _fill_params(self):
        p = self._profile()
        q = self.v_q.get().lower()
        self.tv_p.delete(*self.tv_p.get_children())
        groups: dict[str, str] = {}
        for c in p.channels:
            if q and q not in c.name.lower() and q not in c.group.lower():
                continue
            g = c.group or "-"
            if g not in groups:
                groups[g] = self.tv_p.insert("", "end", text=g, open=True)
            self.tv_p.insert(groups[g], "end", iid="c:" + c.name, text=f"{ON if c.name in self.sel else OFF}  {c.name}",
                             values=(c.unit, c.id or "=" ))
        self.lbl_count.configure(text=f"{len(self.sel)} / {len(p.channels)} {self.T['selected']}")

    def _toggle(self, ev):
        if self.engine:
            return
        iid = self.tv_p.identify_row(ev.y) if ev.type == tk.EventType.ButtonPress else self.tv_p.focus()
        if not iid or not iid.startswith("c:"):
            return
        name = iid[2:]
        self.sel.symmetric_difference_update({name})
        self.tv_p.item(iid, text=f"{ON if name in self.sel else OFF}  {name}")
        self.lbl_count.configure(text=f"{len(self.sel)} / {len(self._profile().channels)} {self.T['selected']}")

    def _sel_defaults(self):
        self.sel = {c.name for c in self._profile().channels if c.default}
        self._fill_params()

    def _sel_all(self):
        self.sel = {c.name for c in self._profile().channels}
        self._fill_params()

    def _sel_none(self):
        self.sel = set()
        self._fill_params()

    # ---------- ustawienia ----------
    def _iface_changed(self):
        self.cb_dev.configure(state="readonly" if self.v_iface.get() == "J2534" else "disabled")

    def _dll(self):
        return next((d for n, d in self.devs if n == self.v_dev.get()), "")

    def _csv_dir(self):
        d = self.v_dir.get()
        os.makedirs(d, exist_ok=True)
        return d

    def _pick_dir(self):
        d = filedialog.askdirectory(initialdir=self.v_dir.get())
        if d:
            self.v_dir.set(d)

    def _save_cfg(self):
        p = self._profile()
        self.cfg.update(interface=self.v_iface.get(), j2534_dll=self._dll(), csv_dir=self.v_dir.get(),
                        csv_style=self.v_csv.get(), profile=p.id)
        self.cfg.setdefault("selected", {})[p.id] = sorted(self.sel)
        config.save(self.cfg)

    def _toggle_lang(self):
        self._save_cfg()
        self.cfg["lang"] = "en" if self.cfg.get("lang", "pl") == "pl" else "pl"
        config.save(self.cfg)
        if self.engine:
            return
        self.destroy()
        App().mainloop()

    def _import(self):
        f = filedialog.askopenfilename(filetypes=[("VW_Flash parameters", "*.csv")])
        if not f:
            return
        name = simpledialog.askstring(APP_NAME, self.T["import_name"], parent=self)
        if not name:
            return
        try:
            import_vwflash_csv(f, name)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(APP_NAME, str(e))
            return
        self.profiles = list_profiles()
        self.cb_prof.configure(values=[p.name for p in self.profiles])
        self.v_prof.set(name)
        self._load_profile()

    def _import_pdx(self):
        from .pdx_import import import_pdx

        f = filedialog.askopenfilename(filetypes=[("PDX (ODX)", "*.pdx")])
        if not f:
            return
        name = simpledialog.askstring(APP_NAME, self.T["import_name"], parent=self, initialvalue=os.path.splitext(os.path.basename(f))[0])
        if not name:
            return
        self.config(cursor="watch")
        self.update()
        try:
            fn, n = import_pdx(f, name)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(APP_NAME, str(e))
            return
        finally:
            self.config(cursor="")
        self.profiles = list_profiles()
        self.cb_prof.configure(values=[p.name for p in self.profiles])
        self.v_prof.set(name)
        self._load_profile()
        messagebox.showinfo(APP_NAME, f"{n} parametrów → {fn.name}")

    # ---------- logowanie ----------
    def _start_stop(self):
        if self.engine:
            self.engine.stop()
            self.btn.configure(state="disabled")
            return
        if not self.sel:
            messagebox.showinfo(APP_NAME, self.T["no_sel"])
            return
        self._save_cfg()
        p = self._profile()
        order = [c.name for c in p.channels if c.name in self.sel]
        self.engine = LoggerEngine(p, order, self.v_iface.get(), self._dll(), self._csv_dir(), self.v_csv.get(),
                                   float(self.cfg.get("max_hz", 50)))
        self.tv_v.delete(*self.tv_v.get_children())
        self.rows = {}
        self.btn.configure(text=self.T["stop"], bg="#c62828")
        self.engine.start()

    def _poll(self):
        eng = self.engine
        last_vals = None
        if eng:
            try:
                while True:
                    kind, data = eng.q.get_nowait()
                    if kind == "values":
                        last_vals = data
                    elif kind == "started":
                        units = {c.name: c.unit for c in eng.p.channels}
                        for n in data:
                            self.rows[n] = self.tv_v.insert("", "end", values=(n, "", units.get(n, "")))
                        self.v_status.set(f"● REC  {eng.csv_path.name if eng.csv_path else ''}")
                    elif kind in ("status", "warn"):
                        self.v_status.set(data)
                    elif kind == "rate":
                        self.v_rate.set(f"{data:.1f} {self.T['rate']}")
                    elif kind == "error":
                        messagebox.showerror(APP_NAME, data)
                    elif kind == "saved":
                        self.v_status.set(self.T["saved"] + data)
                    elif kind == "stopped":
                        self.engine = None
                        self.btn.configure(text=self.T["start"], bg="#2e7d32", state="normal")
                        self.v_rate.set("")
                        break
            except queue.Empty:
                pass
        if last_vals:
            _t, vals = last_vals
            for n, iid in self.rows.items():
                v = vals.get(n)
                self.tv_v.set(iid, "value", "-" if v is None else f"{v:.2f}".rstrip("0").rstrip("."))
        self.after(50, self._poll)

    def _close(self):
        self._save_cfg()
        if self.engine:
            self.engine.stop()
        self.destroy()


def main():
    App().mainloop()
