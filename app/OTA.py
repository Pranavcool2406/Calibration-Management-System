#!/usr/bin/env python3
"""
Air Sampler OTA Flash Tool  –  Production Grade
iOS-themed desktop app built with tkinter + ttk
SQLite device registry · Mass flash · Per-device progress
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
import sqlite3, threading, os, sys, time, re, json
from pathlib import Path
from datetime import datetime

# ── Optional requests import ──────────────────────────────────────────────────
try:
    import requests
    REQUESTS_OK = True
except ImportError:
    REQUESTS_OK = False

# ── OTA Config ────────────────────────────────────────────────────────────────
OTA_USER     = "admin"
OTA_PASSWORD = "airsampler"
OTA_TIMEOUT  = 90        # seconds per device
DB_PATH      = Path.home() / ".ota_flash_tool.db"

# ── iOS Design Tokens ─────────────────────────────────────────────────────────
IOS = dict(
    # Backgrounds
    bg_primary    = "#F2F2F7",
    bg_secondary  = "#FFFFFF",
    bg_tertiary   = "#E5E5EA",
    bg_grouped    = "#F2F2F7",
    bg_dark       = "#1C1C1E",
    bg_card       = "#FFFFFF",
    bg_sidebar    = "#F9F9F9",

    # Labels
    lbl_primary   = "#000000",
    lbl_secondary = "#3C3C43",
    lbl_tertiary  = "#8E8E93",
    lbl_placeholder = "#C7C7CC",

    # iOS tint
    blue          = "#007AFF",
    blue_dark     = "#0051A8",
    green         = "#34C759",
    green_dark    = "#248A3D",
    red           = "#FF3B30",
    orange        = "#FF9500",
    yellow        = "#FFCC00",
    gray          = "#8E8E93",
    gray2         = "#AEAEB2",
    gray3         = "#C7C7CC",
    gray4         = "#D1D1D6",
    gray5         = "#E5E5EA",
    gray6         = "#F2F2F7",

    # Typography (system font on macOS/Linux fallback)
    font_title    = ("SF Pro Display", 24, "bold"),
    font_headline = ("SF Pro Text", 15, "bold"),
    font_body     = ("SF Pro Text", 13),
    font_callout  = ("SF Pro Text", 13),
    font_subhead  = ("SF Pro Text", 12),
    font_caption  = ("SF Pro Text", 11),
    font_caption2 = ("SF Pro Text", 10),
    font_mono     = ("SF Mono", 12),

    radius        = 10,
    separator     = "#C6C6C8",
)

# Fallback fonts if SF Pro not installed
def ios_font(size=13, weight="normal", mono=False):
    candidates = (
        ["SF Pro Text","SF Pro Display","SF Mono"] if not mono
        else ["SF Mono","Menlo","Courier New"]
    )
    candidates += [".AppleSystemUIFont","Helvetica Neue","Helvetica","Arial"]
    return (candidates[0], size, weight)


# ── Database ──────────────────────────────────────────────────────────────────
def db_connect():
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn

def db_init():
    with db_connect() as c:
        c.execute("""
            CREATE TABLE IF NOT EXISTS devices (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                name      TEXT    NOT NULL,
                ip        TEXT    NOT NULL,
                branch    TEXT    NOT NULL DEFAULT 'Default',
                unit      TEXT    NOT NULL DEFAULT 'Unit-1',
                location  TEXT    DEFAULT '',
                notes     TEXT    DEFAULT '',
                last_seen TEXT    DEFAULT '',
                last_fw   TEXT    DEFAULT '',
                created   TEXT    DEFAULT (datetime('now'))
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS flash_log (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                device_id INTEGER,
                device_name TEXT,
                ip        TEXT,
                status    TEXT,
                firmware  TEXT,
                ts        TEXT DEFAULT (datetime('now'))
            )
        """)

def db_devices(branch=None, unit=None, search=None):
    q = "SELECT * FROM devices WHERE 1=1"
    params = []
    if branch and branch != "All Branches":
        q += " AND branch=?"; params.append(branch)
    if unit and unit != "All Units":
        q += " AND unit=?"; params.append(unit)
    if search:
        q += " AND (name LIKE ? OR ip LIKE ? OR location LIKE ?)"
        s = f"%{search}%"
        params += [s, s, s]
    q += " ORDER BY branch, unit, name"
    with db_connect() as c:
        return [dict(r) for r in c.execute(q, params)]

def db_branches():
    with db_connect() as c:
        return ["All Branches"] + [
            r[0] for r in c.execute("SELECT DISTINCT branch FROM devices ORDER BY branch")
        ]

def db_units(branch=None):
    q = "SELECT DISTINCT unit FROM devices"
    params = []
    if branch and branch != "All Branches":
        q += " WHERE branch=?"; params.append(branch)
    q += " ORDER BY unit"
    with db_connect() as c:
        return ["All Units"] + [r[0] for r in c.execute(q, params)]

def db_add(name, ip, branch, unit, location="", notes=""):
    with db_connect() as c:
        c.execute(
            "INSERT INTO devices (name,ip,branch,unit,location,notes) VALUES (?,?,?,?,?,?)",
            (name, ip, branch, unit, location, notes)
        )

def db_update(dev_id, **kw):
    sets = ", ".join(f"{k}=?" for k in kw)
    vals = list(kw.values()) + [dev_id]
    with db_connect() as c:
        c.execute(f"UPDATE devices SET {sets} WHERE id=?", vals)

def db_delete(dev_id):
    with db_connect() as c:
        c.execute("DELETE FROM devices WHERE id=?", (dev_id,))

def db_log(dev_id, name, ip, status, firmware):
    with db_connect() as c:
        c.execute(
            "INSERT INTO flash_log (device_id,device_name,ip,status,firmware) VALUES (?,?,?,?,?)",
            (dev_id, name, ip, status, firmware)
        )

def db_logs(limit=200):
    with db_connect() as c:
        return [dict(r) for r in c.execute(
            "SELECT * FROM flash_log ORDER BY ts DESC LIMIT ?", (limit,)
        )]


# ── OTA Flash Worker ──────────────────────────────────────────────────────────
def flash_device(ip, firmware_path, progress_cb, status_cb):
    """
    Returns (True, "OK") or (False, "error message")
    progress_cb(0-100), status_cb(str)
    """
    if not REQUESTS_OK:
        return False, "requests library not installed"

    base = f"http://{ip}"
    session = requests.Session()
    status_cb("Connecting…")

    try:
        # 1. Login
        status_cb("Authenticating…")
        r = session.post(
            f"{base}/OTA/login",
            data={"u": OTA_USER, "p": OTA_PASSWORD},
            timeout=10, allow_redirects=True
        )
        if "Firmware Update" not in r.text and "flash" not in r.text.lower():
            return False, "Auth failed – check credentials / IP"

        # 2. Upload firmware with progress
        status_cb("Uploading firmware…")
        fsize = os.path.getsize(firmware_path)

        class ProgressFile:
            def __init__(self, path, cb):
                self._f = open(path, "rb")
                self._cb = cb
                self._total = os.path.getsize(path)
                self._sent = 0
            def read(self, n=-1):
                chunk = self._f.read(n)
                if chunk:
                    self._sent += len(chunk)
                    pct = int(self._sent / self._total * 100)
                    self._cb(pct)
                return chunk
            def __len__(self):
                return self._total
            def close(self):
                self._f.close()

        pf = ProgressFile(firmware_path, progress_cb)

        r = session.post(
            f"{base}/OTA/upload",
            data=pf,
            headers={"Content-Length": str(fsize),
                     "Content-Type": "application/octet-stream"},
            timeout=OTA_TIMEOUT,
            stream=False
        )
        pf.close()

        if r.status_code == 200:
            progress_cb(100)
            status_cb("Complete ✓")
            return True, "OK"
        else:
            return False, f"HTTP {r.status_code}: {r.text[:120]}"

    except requests.exceptions.ConnectTimeout:
        return False, "Connection timeout – device offline?"
    except requests.exceptions.ConnectionError as e:
        return False, f"Cannot reach {ip}"
    except Exception as e:
        return False, str(e)[:120]


# ══════════════════════════════════════════════════════════════════════════════
#  iOS-style Widgets
# ══════════════════════════════════════════════════════════════════════════════

class RoundedFrame(tk.Canvas):
    """Canvas that draws a rounded-rect card."""
    def __init__(self, parent, radius=12, bg=IOS["bg_card"],
                 border_color=IOS["gray4"], border_width=1, **kw):
        super().__init__(parent, highlightthickness=0,
                         bg=parent.cget("bg"), **kw)
        self._r    = radius
        self._bg   = bg
        self._bc   = border_color
        self._bw   = border_width
        self._frame = tk.Frame(self, bg=bg)
        self.bind("<Configure>", self._redraw)
        self._frame.place(relx=0, rely=0, relwidth=1, relheight=1,
                          x=border_width+1, y=border_width+1,
                          width=-(border_width+1)*2,
                          height=-(border_width+1)*2)

    def _redraw(self, *_):
        self.delete("bg")
        w, h = self.winfo_width(), self.winfo_height()
        r = self._r
        self._round_rect(2, 2, w-2, h-2, r, self._bc, self._bg)

    def _round_rect(self, x1, y1, x2, y2, r, outline, fill):
        self.create_arc(x1,   y1,   x1+2*r, y1+2*r, start=90,  extent=90,  fill=fill, outline=outline, tags="bg")
        self.create_arc(x2-2*r,y1,  x2,     y1+2*r, start=0,   extent=90,  fill=fill, outline=outline, tags="bg")
        self.create_arc(x2-2*r,y2-2*r,x2,   y2,     start=270, extent=90,  fill=fill, outline=outline, tags="bg")
        self.create_arc(x1,   y2-2*r,x1+2*r,y2,     start=180, extent=90,  fill=fill, outline=outline, tags="bg")
        self.create_rectangle(x1+r,y1,   x2-r,y2,   fill=fill, outline=fill, tags="bg")
        self.create_rectangle(x1,  y1+r, x2,  y2-r, fill=fill, outline=fill, tags="bg")
        # border lines
        self.create_line(x1+r,y1, x2-r,y1, fill=outline, tags="bg")
        self.create_line(x1+r,y2, x2-r,y2, fill=outline, tags="bg")
        self.create_line(x1,y1+r, x1,y2-r, fill=outline, tags="bg")
        self.create_line(x2,y1+r, x2,y2-r, fill=outline, tags="bg")

    @property
    def inner(self):
        return self._frame


class IOSButton(tk.Button):
    def __init__(self, parent, text="", command=None, style="filled",
                 color=None, **kw):
        def _tint(hex_color, alpha=0.12):            # ← ADD FROM HERE
            try:
                h = hex_color.lstrip("#")
                r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
                tr = int(255 + (r - 255) * alpha)
                tg = int(255 + (g - 255) * alpha)
                tb = int(255 + (b - 255) * alpha)
                return f"#{tr:02x}{tg:02x}{tb:02x}"
            except Exception:
                return "#FFFFFF"
        tint_bg = _tint(color or IOS["blue"])
        colors = {
            "filled":      (color or IOS["blue"], "#FFFFFF"),
            "tinted":      (tint_bg, color or IOS["blue"]),
            "plain":       (IOS["bg_primary"], color or IOS["blue"]),
            "destructive": (IOS["red"], "#FFFFFF"),
        }                                             # ← TO HERE
        bg, fg = colors.get(style, colors["filled"])
        super().__init__(
            parent, text=text, command=command,
            bg=bg, fg=fg, activebackground=bg, activeforeground=fg,
            font=ios_font(14, "bold"),
            relief="flat", bd=0, cursor="hand2",
            padx=18, pady=9,
            **kw
        )
        self._bg = bg
        self.bind("<Enter>", lambda e: self.config(bg=self._darken(bg, 0.1)))
        self.bind("<Leave>", lambda e: self.config(bg=bg))

    def _darken(self, hex_color, factor):
        try:
            h = hex_color.lstrip("#")
            if len(h) != 6: return hex_color
            r,g,b = int(h[:2],16), int(h[2:4],16), int(h[4:],16)
            r = max(0, int(r*(1-factor)))
            g = max(0, int(g*(1-factor)))
            b = max(0, int(b*(1-factor)))
            return f"#{r:02x}{g:02x}{b:02x}"
        except:
            return hex_color


class IOSProgressBar(tk.Frame):
    """Thin iOS-style progress bar."""
    def __init__(self, parent, height=4, **kw):
        super().__init__(parent, bg=IOS["gray5"], height=height, **kw)
        self._bar = tk.Frame(self, bg=IOS["blue"], height=height)
        self._bar.place(x=0, y=0, relheight=1, relwidth=0)
        self._pct = 0

    def set(self, pct):
        self._pct = max(0, min(100, pct))
        self._bar.place(relwidth=self._pct/100)
        color = IOS["green"] if self._pct >= 100 else IOS["blue"]
        self._bar.config(bg=color)
        self.update_idletasks()

    def reset(self):
        self.set(0)
        self._bar.config(bg=IOS["blue"])

    @property
    def value(self):
        return self._pct


class IOSSegmentControl(tk.Frame):
    """Segmented control."""
    def __init__(self, parent, options, command=None, **kw):
        super().__init__(parent, bg=IOS["gray5"],
                         bd=0, highlightthickness=0, **kw)
        self._btns = []
        self._var  = tk.StringVar(value=options[0])
        self._cmd  = command
        for opt in options:
            b = tk.Button(self, text=opt,
                          font=ios_font(12, "bold"),
                          relief="flat", bd=0,
                          cursor="hand2", padx=12, pady=5,
                          command=lambda o=opt: self._select(o))
            b.pack(side="left")
            self._btns.append((opt, b))
        self._select(options[0])

    def _select(self, opt):
        self._var.set(opt)
        for o, b in self._btns:
            if o == opt:
                b.config(bg=IOS["bg_card"], fg=IOS["blue"],
                         font=ios_font(12,"bold"))
            else:
                b.config(bg=IOS["gray5"], fg=IOS["lbl_secondary"],
                         font=ios_font(12))
        if self._cmd:
            self._cmd(opt)

    def get(self):
        return self._var.get()


class IOSEntry(tk.Entry):
    def __init__(self, parent, placeholder="", **kw):
        self._ph  = placeholder
        self._active = False
        super().__init__(parent,
                         font=ios_font(13),
                         bg=IOS["bg_card"],
                         fg=IOS["lbl_secondary"],
                         insertbackground=IOS["blue"],
                         relief="flat",
                         highlightthickness=1,
                         highlightbackground=IOS["gray4"],
                         highlightcolor=IOS["blue"],
                         **kw)
        self._show_placeholder()
        self.bind("<FocusIn>",  self._on_focus)
        self.bind("<FocusOut>", self._on_blur)

    def _show_placeholder(self):
        if not self.get():
            self.insert(0, self._ph)
            self.config(fg=IOS["lbl_placeholder"])

    def _on_focus(self, *_):
        if not self._active:
            self.delete(0, "end")
            self.config(fg=IOS["lbl_primary"])
            self._active = True

    def _on_blur(self, *_):
        if not self.get():
            self._active = False
            self._show_placeholder()

    def real_value(self):
        v = self.get()
        return "" if v == self._ph else v


class Separator(tk.Frame):
    def __init__(self, parent, orient="h", **kw):
        color = kw.pop("color", IOS["separator"])
        if orient == "h":
            super().__init__(parent, height=1, bg=color, **kw)
        else:
            super().__init__(parent, width=1, bg=color, **kw)


# ══════════════════════════════════════════════════════════════════════════════
#  Dialogs
# ══════════════════════════════════════════════════════════════════════════════

class DeviceDialog(tk.Toplevel):
    """Add / Edit device dialog – iOS sheet style."""
    def __init__(self, parent, device=None, on_save=None):
        super().__init__(parent)
        self._on_save = on_save
        self._editing = device
        title = "Edit Device" if device else "Add Device"
        self.title(title)
        self.resizable(False, False)
        self.configure(bg=IOS["bg_primary"])
        self.grab_set()

        # ── Header
        hdr = tk.Frame(self, bg=IOS["bg_card"], pady=14)
        hdr.pack(fill="x")
        tk.Label(hdr, text=title, font=ios_font(17,"bold"),
                 bg=IOS["bg_card"], fg=IOS["lbl_primary"]).pack()

        Separator(self).pack(fill="x")

        # ── Form
        form = tk.Frame(self, bg=IOS["bg_primary"], padx=20, pady=16)
        form.pack(fill="x")

        def field(label, row, ph="", value=""):
            tk.Label(form, text=label, font=ios_font(11),
                     bg=IOS["bg_primary"], fg=IOS["lbl_secondary"]).grid(
                row=row, column=0, sticky="w", pady=(8,0))
            e = IOSEntry(form, placeholder=ph, width=28)
            e.grid(row=row+1, column=0, columnspan=2, sticky="ew", pady=(2,0))
            form.columnconfigure(0, weight=1)
            if value:
                e._active = True
                e.delete(0,"end")
                e.insert(0, value)
                e.config(fg=IOS["lbl_primary"])
            return e

        v = device or {}
        self._name     = field("Device Name",   0, "e.g. AirSampler-01", v.get("name",""))
        self._ip       = field("IP Address",    2, "e.g. 192.168.1.100", v.get("ip",""))
        self._branch   = field("Branch",        4, "e.g. Mumbai HQ",     v.get("branch",""))
        self._unit     = field("Unit",          6, "e.g. Unit-A",        v.get("unit",""))
        self._location = field("Location/Room", 8, "Optional",           v.get("location",""))
        self._notes    = field("Notes",        10, "Optional",           v.get("notes",""))

        Separator(self).pack(fill="x")

        # ── Buttons
        btn_row = tk.Frame(self, bg=IOS["bg_primary"], padx=20, pady=14)
        btn_row.pack(fill="x")
        IOSButton(btn_row, "Cancel", command=self.destroy, style="plain").pack(side="left")
        IOSButton(btn_row, "Save", command=self._save).pack(side="right")

        self.update_idletasks()
        # Center on parent
        x = parent.winfo_x() + (parent.winfo_width() - self.winfo_reqwidth()) // 2
        y = parent.winfo_y() + (parent.winfo_height() - self.winfo_reqheight()) // 2
        self.geometry(f"+{x}+{y}")

    def _save(self):
        name   = self._name.real_value().strip()
        ip     = self._ip.real_value().strip()
        branch = self._branch.real_value().strip() or "Default"
        unit   = self._unit.real_value().strip() or "Unit-1"
        loc    = self._location.real_value().strip()
        notes  = self._notes.real_value().strip()

        if not name or not ip:
            messagebox.showwarning("Missing Fields",
                "Device Name and IP Address are required.", parent=self)
            return
        ip_re = r"^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$"
        if not re.match(ip_re, ip):
            messagebox.showwarning("Invalid IP",
                "Please enter a valid IPv4 address.", parent=self)
            return

        if self._editing:
            db_update(self._editing["id"],
                      name=name, ip=ip, branch=branch,
                      unit=unit, location=loc, notes=notes)
        else:
            db_add(name, ip, branch, unit, loc, notes)

        if self._on_save:
            self._on_save()
        self.destroy()


class LogWindow(tk.Toplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.title("Flash History")
        self.geometry("780x500")
        self.configure(bg=IOS["bg_primary"])
        self.grab_set()

        tk.Label(self, text="Flash History", font=ios_font(17,"bold"),
                 bg=IOS["bg_primary"], fg=IOS["lbl_primary"],
                 pady=14).pack()

        cols = ("ts","device_name","ip","status","firmware")
        tree = ttk.Treeview(self, columns=cols, show="headings", height=20)
        heads = ("Timestamp","Device","IP","Status","Firmware")
        widths = (160, 140, 120, 80, 200)
        for c, h, w in zip(cols, heads, widths):
            tree.heading(c, text=h)
            tree.column(c, width=w, anchor="center")

        # Tags
        style = ttk.Style()
        style.configure("Treeview", font=ios_font(12),
                        rowheight=26, background=IOS["bg_card"])
        style.configure("Treeview.Heading", font=ios_font(12,"bold"))
        tree.tag_configure("ok",  foreground=IOS["green_dark"])
        tree.tag_configure("err", foreground=IOS["red"])

        sb = ttk.Scrollbar(self, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=sb.set)
        tree.pack(side="left", fill="both", expand=True, padx=(16,0), pady=8)
        sb.pack(side="right", fill="y", pady=8, padx=(0,16))

        for log in db_logs():
            tag = "ok" if log["status"] == "OK" else "err"
            fw  = os.path.basename(log.get("firmware","") or "")
            tree.insert("", "end",
                values=(log["ts"], log["device_name"], log["ip"],
                        log["status"], fw),
                tags=(tag,))


# ══════════════════════════════════════════════════════════════════════════════
#  Device Row Widget (inside the scrollable list)
# ══════════════════════════════════════════════════════════════════════════════

class DeviceRow(tk.Frame):
    """One device row with checkbox, status, progress bar."""
    def __init__(self, parent, device, on_edit, on_delete, on_check, **kw):
        super().__init__(parent, bg=IOS["bg_card"], **kw)
        self._dev   = device
        self._on_edit   = on_edit
        self._on_delete = on_delete
        self._on_check  = on_check

        self.checked  = tk.BooleanVar(value=False)
        self._status  = "idle"   # idle | flashing | ok | error

        # ── Layout
        row = tk.Frame(self, bg=IOS["bg_card"], padx=14, pady=10)
        row.pack(fill="x")

        # Checkbox
        cb = tk.Checkbutton(row, variable=self.checked,
                            bg=IOS["bg_card"], activebackground=IOS["bg_card"],
                            command=lambda: on_check(self))
        cb.pack(side="left", padx=(0,8))

        # Status dot canvas
        self._dot_canvas = tk.Canvas(row, width=10, height=10,
                                     bg=IOS["bg_card"], highlightthickness=0)
        self._dot_canvas.pack(side="left", padx=(0,8))
        self._dot = self._dot_canvas.create_oval(1,1,9,9,
                    fill=IOS["gray3"], outline="")

        # Info block
        info = tk.Frame(row, bg=IOS["bg_card"])
        info.pack(side="left", fill="x", expand=True)

        top_row = tk.Frame(info, bg=IOS["bg_card"])
        top_row.pack(fill="x")

        self._name_lbl = tk.Label(top_row, text=device["name"],
                                   font=ios_font(13,"bold"),
                                   bg=IOS["bg_card"], fg=IOS["lbl_primary"])
        self._name_lbl.pack(side="left")

        # Badge: branch / unit
        badge_txt = f"{device['branch']}  ›  {device['unit']}"
        tk.Label(top_row, text=badge_txt,
                 font=ios_font(10), bg="#E8F4FD",
                 fg=IOS["blue"], padx=6, pady=1).pack(side="left", padx=8)

        bot_row = tk.Frame(info, bg=IOS["bg_card"])
        bot_row.pack(fill="x", pady=(2,0))

        self._ip_lbl = tk.Label(bot_row, text=device["ip"],
                                 font=ios_font(12,"normal"),
                                 bg=IOS["bg_card"], fg=IOS["lbl_secondary"])
        self._ip_lbl.pack(side="left")

        if device.get("location"):
            tk.Label(bot_row, text=f"  ·  {device['location']}",
                     font=ios_font(12), bg=IOS["bg_card"],
                     fg=IOS["lbl_tertiary"]).pack(side="left")

        # Status label
        self._status_lbl = tk.Label(info, text="",
                                     font=ios_font(11),
                                     bg=IOS["bg_card"],
                                     fg=IOS["lbl_tertiary"])
        self._status_lbl.pack(fill="x", pady=(2,0))

        # Progress bar
        self._progress = IOSProgressBar(self, height=3)
        self._progress.pack(fill="x", padx=14, pady=(0,4))
        self._progress.pack_forget()

        # % label
        self._pct_lbl = tk.Label(self, text="",
                                  font=ios_font(10),
                                  bg=IOS["bg_card"],
                                  fg=IOS["blue"])
        self._pct_lbl.pack()
        self._pct_lbl.pack_forget()

        # Buttons
        btn_col = tk.Frame(row, bg=IOS["bg_card"])
        btn_col.pack(side="right", padx=(8,0))

        edit_btn = tk.Button(btn_col, text="✎",
                             font=ios_font(14), bg=IOS["bg_card"],
                             fg=IOS["blue"], relief="flat", cursor="hand2",
                             command=lambda: on_edit(device))
        edit_btn.pack(pady=(0,4))

        del_btn = tk.Button(btn_col, text="✕",
                            font=ios_font(13), bg=IOS["bg_card"],
                            fg=IOS["red"], relief="flat", cursor="hand2",
                            command=lambda: on_delete(device))
        del_btn.pack()

        Separator(self, color=IOS["separator"]).pack(fill="x", padx=14)

    def update_device(self, device):
        self._dev = device
        self._name_lbl.config(text=device["name"])
        self._ip_lbl.config(text=device["ip"])

    def set_progress(self, pct, status_text="", state="flashing"):
        """Called from worker thread via after()."""
        self._progress.pack(fill="x", padx=14, pady=(0,0))
        self._pct_lbl.pack()
        self._progress.set(pct)
        self._pct_lbl.config(text=f"{pct}%")
        self._status_lbl.config(text=status_text)
        self._set_dot(state)

    def set_done(self, ok, message=""):
        color = IOS["green"] if ok else IOS["red"]
        self._set_dot("ok" if ok else "error")
        self._status_lbl.config(
            text=f"✓ {message}" if ok else f"✗ {message}",
            fg=color
        )
        self._pct_lbl.config(
            text="100%" if ok else "",
            fg=color
        )
        if ok:
            self._progress.set(100)

    def reset_ui(self):
        self._progress.reset()
        self._progress.pack_forget()
        self._pct_lbl.pack_forget()
        self._pct_lbl.config(text="")
        self._status_lbl.config(text="", fg=IOS["lbl_tertiary"])
        self._set_dot("idle")

    def _set_dot(self, state):
        colors = {
            "idle":     IOS["gray3"],
            "flashing": IOS["orange"],
            "ok":       IOS["green"],
            "error":    IOS["red"],
        }
        self._dot_canvas.itemconfig(self._dot, fill=colors.get(state, IOS["gray3"]))


# ══════════════════════════════════════════════════════════════════════════════
#  Main Application
# ══════════════════════════════════════════════════════════════════════════════

class OTAFlashTool(tk.Tk):
    def __init__(self):
        super().__init__()
        db_init()
        self.title("Air Sampler — OTA Flash Tool")
        self.geometry("1060x720")
        self.minsize(880, 580)
        self.configure(bg=IOS["bg_primary"])

        # State
        self._firmware_path = tk.StringVar(value="")
        self._branch_var    = tk.StringVar(value="All Branches")
        self._unit_var      = tk.StringVar(value="All Units")
        self._search_var    = tk.StringVar(value="")
        self._rows: list[DeviceRow] = []
        self._flashing      = False

        self._build_ui()
        self._load_devices()

        # Watch for filter changes
        self._branch_var.trace_add("write", lambda *_: self._load_devices())
        self._unit_var.trace_add("write",   lambda *_: self._load_devices())

        if not REQUESTS_OK:
            self._show_banner(
                "⚠️  'requests' library not installed. Run:  pip install requests",
                color=IOS["orange"]
            )

    # ── UI Construction ───────────────────────────────────────────────────────

    def _build_ui(self):
        # ── Top navigation bar
        nav = tk.Frame(self, bg=IOS["bg_card"], pady=0)
        nav.pack(fill="x", side="top")

        nav_inner = tk.Frame(nav, bg=IOS["bg_card"], padx=20, pady=12)
        nav_inner.pack(fill="x")

        # Logo + Title
        title_frm = tk.Frame(nav_inner, bg=IOS["bg_card"])
        title_frm.pack(side="left")
        tk.Label(title_frm, text="✈", font=ios_font(22),
                 bg=IOS["bg_card"], fg=IOS["blue"]).pack(side="left", padx=(0,8))
        tk.Label(title_frm, text="Air Sampler OTA", font=ios_font(18,"bold"),
                 bg=IOS["bg_card"], fg=IOS["lbl_primary"]).pack(side="left")
        tk.Label(title_frm, text=" · Flash Tool", font=ios_font(14),
                 bg=IOS["bg_card"], fg=IOS["lbl_tertiary"]).pack(side="left")

        # Nav buttons
        nav_btn_frm = tk.Frame(nav_inner, bg=IOS["bg_card"])
        nav_btn_frm.pack(side="right")
        tk.Button(nav_btn_frm, text="📋 History",
                  font=ios_font(12), bg=IOS["bg_card"], fg=IOS["blue"],
                  relief="flat", cursor="hand2",
                  command=self._show_log).pack(side="left", padx=8)
        tk.Button(nav_btn_frm, text="➕ Add Device",
                  font=ios_font(12), bg=IOS["blue"], fg="white",
                  relief="flat", cursor="hand2", padx=10, pady=6,
                  command=self._add_device).pack(side="left")

        Separator(nav).pack(fill="x")

        # ── Banner (hidden by default)
        self._banner_frm = tk.Frame(self, bg=IOS["orange"], padx=16, pady=8)
        self._banner_lbl = tk.Label(self._banner_frm, text="",
                                     font=ios_font(12), bg=IOS["orange"],
                                     fg="white")
        self._banner_lbl.pack()

        # ── Main body: toolbar + scrollable list
        body = tk.Frame(self, bg=IOS["bg_primary"])
        body.pack(fill="both", expand=True)

        # ── Left sidebar: firmware + filter
        sidebar = tk.Frame(body, bg=IOS["bg_sidebar"], width=280)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)

        self._build_sidebar(sidebar)
        Separator(body, orient="v").pack(side="left", fill="y")

        # ── Right: device list
        right = tk.Frame(body, bg=IOS["bg_primary"])
        right.pack(side="left", fill="both", expand=True)
        self._build_device_panel(right)

    def _build_sidebar(self, parent):
        pad = dict(padx=16, pady=0)

        # ── Firmware section
        sec = tk.Frame(parent, bg=IOS["bg_sidebar"])
        sec.pack(fill="x", pady=(20,0))

        tk.Label(sec, text="FIRMWARE", font=ios_font(11,"bold"),
                 bg=IOS["bg_sidebar"], fg=IOS["lbl_tertiary"],
                 **pad).pack(anchor="w")

        fw_card = tk.Frame(sec, bg=IOS["bg_card"],
                           highlightthickness=1,
                           highlightbackground=IOS["gray4"])
        fw_card.pack(fill="x", padx=12, pady=8)

        fw_inner = tk.Frame(fw_card, bg=IOS["bg_card"], padx=12, pady=12)
        fw_inner.pack(fill="x")

        self._fw_icon = tk.Label(fw_inner, text="📦",
                                  font=ios_font(28), bg=IOS["bg_card"])
        self._fw_icon.pack()

        self._fw_name_lbl = tk.Label(fw_inner, text="No firmware selected",
                                      font=ios_font(12,"bold"),
                                      bg=IOS["bg_card"], fg=IOS["lbl_secondary"],
                                      wraplength=220, justify="center")
        self._fw_name_lbl.pack(pady=(6,2))

        self._fw_size_lbl = tk.Label(fw_inner, text="",
                                      font=ios_font(11),
                                      bg=IOS["bg_card"], fg=IOS["lbl_tertiary"])
        self._fw_size_lbl.pack()

        IOSButton(fw_inner, "Select .bin File",
                  command=self._pick_firmware,
                  style="tinted").pack(fill="x", pady=(12,0))

        Separator(parent).pack(fill="x", padx=12, pady=(12,0))

        # ── Filter section
        flt = tk.Frame(parent, bg=IOS["bg_sidebar"])
        flt.pack(fill="x", pady=(16,0))

        tk.Label(flt, text="FILTER", font=ios_font(11,"bold"),
                 bg=IOS["bg_sidebar"], fg=IOS["lbl_tertiary"],
                 **pad).pack(anchor="w")

        tk.Label(flt, text="Branch", font=ios_font(12),
                 bg=IOS["bg_sidebar"], fg=IOS["lbl_secondary"],
                 padx=16).pack(anchor="w", pady=(8,2))
        self._branch_menu = ttk.Combobox(flt, textvariable=self._branch_var,
                                          state="readonly", width=24)
        self._branch_menu.pack(padx=16, fill="x")
        self._branch_menu.bind("<<ComboboxSelected>>",
                               lambda _: self._on_branch_change())

        tk.Label(flt, text="Unit", font=ios_font(12),
                 bg=IOS["bg_sidebar"], fg=IOS["lbl_secondary"],
                 padx=16).pack(anchor="w", pady=(10,2))
        self._unit_menu = ttk.Combobox(flt, textvariable=self._unit_var,
                                        state="readonly", width=24)
        self._unit_menu.pack(padx=16, fill="x")

        # Search
        tk.Label(flt, text="Search", font=ios_font(12),
                 bg=IOS["bg_sidebar"], fg=IOS["lbl_secondary"],
                 padx=16).pack(anchor="w", pady=(10,2))
        search_frm = tk.Frame(flt, bg=IOS["bg_card"],
                               highlightthickness=1,
                               highlightbackground=IOS["gray4"])
        search_frm.pack(padx=16, fill="x")
        tk.Label(search_frm, text="🔍", bg=IOS["bg_card"],
                 font=ios_font(13)).pack(side="left", padx=6)
        self._search_entry = tk.Entry(search_frm,
                                       textvariable=self._search_var,
                                       font=ios_font(12),
                                       bg=IOS["bg_card"],
                                       relief="flat", fg=IOS["lbl_primary"])
        self._search_entry.pack(side="left", fill="x", expand=True, pady=7)
        self._search_var.trace_add("write", lambda *_: self._load_devices())

        Separator(parent).pack(fill="x", padx=12, pady=(16,0))

        # ── Selection + Flash section
        act = tk.Frame(parent, bg=IOS["bg_sidebar"])
        act.pack(fill="x", pady=16, padx=12)

        sel_row = tk.Frame(act, bg=IOS["bg_sidebar"])
        sel_row.pack(fill="x", pady=(0,8))
        tk.Button(sel_row, text="Select All",
                  font=ios_font(12), bg=IOS["bg_sidebar"],
                  fg=IOS["blue"], relief="flat", cursor="hand2",
                  command=self._select_all).pack(side="left")
        tk.Button(sel_row, text="Clear",
                  font=ios_font(12), bg=IOS["bg_sidebar"],
                  fg=IOS["lbl_tertiary"], relief="flat", cursor="hand2",
                  command=self._select_none).pack(side="left", padx=8)

        self._sel_lbl = tk.Label(act, text="0 selected",
                                  font=ios_font(11), bg=IOS["bg_sidebar"],
                                  fg=IOS["lbl_tertiary"])
        self._sel_lbl.pack(anchor="w", pady=(0,10))

        self._flash_btn = IOSButton(act, "⚡  Flash Selected Devices",
                                     command=self._start_flash)
        self._flash_btn.pack(fill="x")

        self._stop_btn = IOSButton(act, "⏹  Stop",
                                    command=self._stop_flash,
                                    style="destructive")
        self._stop_btn.pack(fill="x", pady=(8,0))
        self._stop_btn.config(state="disabled")

        # Overall progress
        Separator(parent).pack(fill="x", padx=12, pady=(8,0))
        ovr = tk.Frame(parent, bg=IOS["bg_sidebar"], padx=12)
        ovr.pack(fill="x", pady=12)

        tk.Label(ovr, text="Overall Progress", font=ios_font(11),
                 bg=IOS["bg_sidebar"], fg=IOS["lbl_tertiary"]).pack(anchor="w")
        self._overall_bar = IOSProgressBar(ovr, height=6)
        self._overall_bar.pack(fill="x", pady=(4,0))
        self._overall_lbl = tk.Label(ovr, text="",
                                      font=ios_font(11),
                                      bg=IOS["bg_sidebar"],
                                      fg=IOS["lbl_secondary"])
        self._overall_lbl.pack(anchor="w", pady=(4,0))

    def _build_device_panel(self, parent):
        # Toolbar
        toolbar = tk.Frame(parent, bg=IOS["bg_primary"], padx=16, pady=10)
        toolbar.pack(fill="x")

        self._count_lbl = tk.Label(toolbar, text="Devices",
                                    font=ios_font(15,"bold"),
                                    bg=IOS["bg_primary"], fg=IOS["lbl_primary"])
        self._count_lbl.pack(side="left")

        # Scrollable list
        list_frm = tk.Frame(parent, bg=IOS["bg_primary"])
        list_frm.pack(fill="both", expand=True)

        self._canvas = tk.Canvas(list_frm, bg=IOS["bg_primary"],
                                  highlightthickness=0)
        sb = ttk.Scrollbar(list_frm, orient="vertical",
                            command=self._canvas.yview)
        self._canvas.configure(yscrollcommand=sb.set)
        self._canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        self._list_inner = tk.Frame(self._canvas, bg=IOS["bg_primary"])
        self._canvas_window = self._canvas.create_window(
            (0,0), window=self._list_inner, anchor="nw")

        self._list_inner.bind("<Configure>", self._on_list_resize)
        self._canvas.bind("<Configure>", self._on_canvas_resize)

        # Mousewheel
        self._canvas.bind_all("<MouseWheel>",
            lambda e: self._canvas.yview_scroll(-1*(e.delta//120),"units"))
        self._canvas.bind_all("<Button-4>",
            lambda e: self._canvas.yview_scroll(-1,"units"))
        self._canvas.bind_all("<Button-5>",
            lambda e: self._canvas.yview_scroll(1,"units"))

        # Empty state
        self._empty_lbl = tk.Label(self._list_inner,
            text="No devices yet.\nClick  ➕ Add Device  to get started.",
            font=ios_font(14), bg=IOS["bg_primary"],
            fg=IOS["lbl_tertiary"], justify="center")

    def _on_list_resize(self, *_):
        self._canvas.configure(scrollregion=self._canvas.bbox("all"))

    def _on_canvas_resize(self, e):
        self._canvas.itemconfig(self._canvas_window, width=e.width)

    # ── Device loading ────────────────────────────────────────────────────────

    def _load_devices(self):
        # Refresh filter dropdowns
        branches = db_branches()
        current_b = self._branch_var.get()
        if current_b not in branches:
            current_b = "All Branches"
        self._branch_menu["values"] = branches
        self._branch_var.set(current_b)

        branch_filter = current_b
        units = db_units(branch_filter if branch_filter != "All Branches" else None)
        current_u = self._unit_var.get()
        if current_u not in units:
            current_u = "All Units"
        self._unit_menu["values"] = units
        self._unit_var.set(current_u)

        search = self._search_var.get().strip()
        devices = db_devices(
            branch=branch_filter,
            unit=current_u,
            search=search if search else None
        )

        # Clear existing rows
        for w in self._list_inner.winfo_children():
            w.destroy()
        self._rows.clear()

        if not devices:
            self._empty_lbl = tk.Label(self._list_inner,
                text="No devices found.",
                font=ios_font(14), bg=IOS["bg_primary"],
                fg=IOS["lbl_tertiary"], justify="center",
                pady=60)
            self._empty_lbl.pack(expand=True)
            self._count_lbl.config(text="Devices (0)")
            self._sel_lbl.config(text="0 selected")
            return

        # Group by branch → unit
        groups: dict = {}
        for d in devices:
            key = (d["branch"], d["unit"])
            groups.setdefault(key, []).append(d)

        prev_branch = None
        for (branch, unit), devs in groups.items():
            # Branch header
            if branch != prev_branch:
                bh = tk.Frame(self._list_inner, bg=IOS["bg_primary"])
                bh.pack(fill="x", padx=16, pady=(16,4))
                tk.Label(bh, text=f"🏢  {branch}",
                         font=ios_font(13,"bold"),
                         bg=IOS["bg_primary"], fg=IOS["lbl_primary"]).pack(side="left")
                prev_branch = branch

            # Unit sub-header
            uh = tk.Frame(self._list_inner, bg=IOS["bg_primary"])
            uh.pack(fill="x", padx=28, pady=(4,2))
            tk.Label(uh, text=f"⊙  {unit}",
                     font=ios_font(12),
                     bg=IOS["bg_primary"], fg=IOS["blue"]).pack(side="left")
            tk.Label(uh, text=f"({len(devs)} device{'s' if len(devs)!=1 else ''})",
                     font=ios_font(11),
                     bg=IOS["bg_primary"], fg=IOS["lbl_tertiary"]).pack(side="left", padx=6)

            # Card grouping
            card = tk.Frame(self._list_inner, bg=IOS["bg_card"],
                            highlightthickness=1,
                            highlightbackground=IOS["gray4"])
            card.pack(fill="x", padx=16, pady=(0,4))

            for dev in devs:
                row = DeviceRow(card, dev,
                                on_edit=self._edit_device,
                                on_delete=self._delete_device,
                                on_check=self._on_check)
                row.pack(fill="x")
                self._rows.append(row)

        self._count_lbl.config(text=f"Devices ({len(devices)})")
        self._update_sel_count()

    # ── Checkbox & selection ──────────────────────────────────────────────────

    def _on_check(self, row):
        self._update_sel_count()

    def _update_sel_count(self):
        n = sum(1 for r in self._rows if r.checked.get())
        self._sel_lbl.config(text=f"{n} selected")

    def _select_all(self):
        for r in self._rows:
            r.checked.set(True)
        self._update_sel_count()

    def _select_none(self):
        for r in self._rows:
            r.checked.set(False)
        self._update_sel_count()

    # ── Firmware picker ───────────────────────────────────────────────────────

    def _pick_firmware(self):
        path = filedialog.askopenfilename(
            title="Select Firmware .bin",
            filetypes=[("Firmware Binary", "*.bin"), ("All Files", "*")]
        )
        if not path:
            return
        self._firmware_path.set(path)
        name = os.path.basename(path)
        size = os.path.getsize(path)
        kb   = size / 1024
        self._fw_name_lbl.config(text=name, fg=IOS["lbl_primary"])
        self._fw_size_lbl.config(
            text=f"{kb:.1f} KB  ({size:,} bytes)" if kb < 1024
            else f"{kb/1024:.2f} MB")
        self._fw_icon.config(text="✅")

    # ── Device CRUD ───────────────────────────────────────────────────────────

    def _add_device(self):
        DeviceDialog(self, on_save=self._load_devices)

    def _edit_device(self, device):
        DeviceDialog(self, device=device, on_save=self._load_devices)

    def _delete_device(self, device):
        if messagebox.askyesno(
            "Delete Device",
            f"Remove '{device['name']}' ({device['ip']}) from the list?",
            parent=self
        ):
            db_delete(device["id"])
            self._load_devices()

    # ── Flash ─────────────────────────────────────────────────────────────────

    def _start_flash(self):
        fw = self._firmware_path.get()
        if not fw or not os.path.exists(fw):
            messagebox.showwarning("No Firmware",
                "Please select a .bin firmware file first.", parent=self)
            return

        selected = [r for r in self._rows if r.checked.get()]
        if not selected:
            messagebox.showwarning("No Devices",
                "Please select at least one device to flash.", parent=self)
            return

        if not messagebox.askyesno("Confirm Flash",
            f"Flash {os.path.basename(fw)}\nto {len(selected)} device(s)?\n\n"
            "Devices will restart automatically.", parent=self):
            return

        self._flashing = True
        self._flash_btn.config(state="disabled")
        self._stop_btn.config(state="normal")

        # Reset all selected rows
        for r in selected:
            r.reset_ui()

        self._overall_bar.reset()
        self._overall_lbl.config(text=f"0 / {len(selected)} complete")

        threading.Thread(
            target=self._flash_worker,
            args=(fw, selected),
            daemon=True
        ).start()

    def _stop_flash(self):
        self._flashing = False
        self._flash_btn.config(state="normal")
        self._stop_btn.config(state="disabled")
        self._overall_lbl.config(text="Stopped by user")

    def _flash_worker(self, fw_path, rows):
        total    = len(rows)
        done     = 0
        success  = 0

        for row in rows:
            if not self._flashing:
                self.after(0, row.set_done, False, "Cancelled")
                continue

            dev = row._dev

            def progress(pct, _row=row, _dev=dev):
                self.after(0, _row.set_progress, pct,
                           f"Flashing… {pct}%", "flashing")

            def status(txt, _row=row):
                self.after(0, _row._status_lbl.config, {"text": txt})

            ok, msg = flash_device(dev["ip"], fw_path, progress, status)

            done += 1
            if ok:
                success += 1
                fw_name = os.path.basename(fw_path)
                db_update(dev["id"],
                          last_seen=datetime.now().strftime("%Y-%m-%d %H:%M"),
                          last_fw=fw_name)
                db_log(dev["id"], dev["name"], dev["ip"], "OK", fw_path)
                self.after(0, row.set_done, True, "Flash complete")
            else:
                db_log(dev["id"], dev["name"], dev["ip"], f"FAIL:{msg}", fw_path)
                self.after(0, row.set_done, False, msg)

            overall_pct = int(done / total * 100)
            self.after(0, self._overall_bar.set, overall_pct)
            self.after(0, self._overall_lbl.config,
                       {"text": f"{done} / {total}  ({success} OK)"})

        self._flashing = False
        self.after(0, self._flash_btn.config, {"state": "normal"})
        self.after(0, self._stop_btn.config,  {"state": "disabled"})
        result = f"Done: {success}/{total} succeeded"
        self.after(0, self._overall_lbl.config, {"text": result})

        if success < total:
            self.after(0, messagebox.showwarning, "Flash Complete",
                       f"{success}/{total} devices flashed successfully.\n"
                       f"{total-success} failed. Check status on each device.")
        else:
            self.after(0, messagebox.showinfo, "Flash Complete",
                       f"All {total} device(s) flashed successfully! ✅")

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _show_log(self):
        LogWindow(self)

    def _show_banner(self, text, color=IOS["orange"]):
        self._banner_frm.config(bg=color)
        self._banner_lbl.config(text=text, bg=color)
        self._banner_frm.pack(fill="x", after=self.winfo_children()[0])

    def _on_branch_change(self):
        self._unit_var.set("All Units")
        self._load_devices()


# ══════════════════════════════════════════════════════════════════════════════
#  Entry Point
# ══════════════════════════════════════════════════════════════════════════════

def main():
    # Apply ttk styles
    root = OTAFlashTool()

    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure("TCombobox",
                    fieldbackground=IOS["bg_card"],
                    background=IOS["bg_card"],
                    foreground=IOS["lbl_primary"],
                    bordercolor=IOS["gray4"],
                    arrowcolor=IOS["blue"],
                    padding=6)
    style.configure("Vertical.TScrollbar",
                    background=IOS["gray5"],
                    troughcolor=IOS["gray6"],
                    arrowcolor=IOS["gray"],
                    relief="flat")
    style.configure("Treeview",
                    background=IOS["bg_card"],
                    fieldbackground=IOS["bg_card"],
                    foreground=IOS["lbl_primary"])
    style.configure("Treeview.Heading",
                    background=IOS["gray6"],
                    foreground=IOS["lbl_secondary"])

    root.mainloop()


if __name__ == "__main__":
    main()