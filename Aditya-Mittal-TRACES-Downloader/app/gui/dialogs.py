"""Modal dialogs and the thread-safe Interaction bridge used by the engine."""
from __future__ import annotations

import io
import queue
import threading
import tkinter as tk
from tkinter import messagebox
from typing import Any, Callable, Optional

import customtkinter as ctk

from .. import years
from ..excel_master import TAN_RE


class GuiInteraction:
    """Engine (worker thread) -> GUI (main thread) requests, answered synchronously."""

    def __init__(self, root: tk.Misc, timeout_min_getter: Callable[[], float]):
        self.root = root
        self.requests: "queue.Queue[tuple[str, tuple, dict, threading.Event]]" = queue.Queue()
        self.timeout_min = timeout_min_getter

    def _call(self, kind: str, *args, **kw) -> Any:
        ev = threading.Event()
        box: dict = {}
        self.requests.put((kind, args, box, ev))
        ev.wait(timeout=max(60.0, self.timeout_min() * 60))
        return box.get("result")

    # -- Interaction protocol -----------------------------------------------------
    def ask_captcha(self, image_png: bytes, context: str) -> Optional[str]:
        return self._call("captcha", image_png, context)

    def ask_manual(self, title: str, message: str, buttons=("Done", "Skip")) -> str:
        return self._call("manual", title, message, buttons) or "Skip"

    def notify(self, message: str) -> None:
        self.requests.put(("notify", (message,), {}, threading.Event()))

    # -- main-thread pump -------------------------------------------------------------
    def pump(self) -> None:
        while True:
            try:
                kind, args, box, ev = self.requests.get_nowait()
            except queue.Empty:
                return
            try:
                if kind == "captcha":
                    box["result"] = CaptchaDialog(self.root, *args).result
                elif kind == "manual":
                    box["result"] = ManualStepDialog(self.root, *args).result
                elif kind == "notify":
                    messagebox.showinfo("TRACES Downloader", args[0], parent=self.root)
            finally:
                ev.set()


def _center(win: ctk.CTkToplevel, parent: tk.Misc, w: int, h: int) -> None:
    parent.update_idletasks()
    x = parent.winfo_rootx() + max(0, (parent.winfo_width() - w) // 2)
    y = parent.winfo_rooty() + max(0, (parent.winfo_height() - h) // 3)
    win.geometry(f"{w}x{h}+{x}+{y}")


class CaptchaDialog(ctk.CTkToplevel):
    def __init__(self, parent, image_png: bytes, context: str):
        super().__init__(parent)
        self.title("Enter CAPTCHA")
        self.result: Optional[str] = None
        _center(self, parent, 460, 330)
        self.attributes("-topmost", True)
        ctk.CTkLabel(self, text=context, justify="left", wraplength=420,
                     font=ctk.CTkFont(weight="bold")).pack(padx=16, pady=(14, 6), anchor="w")
        try:
            from PIL import Image

            img = Image.open(io.BytesIO(image_png))
            if img.width < 20:
                raise ValueError
            scale = min(3.0, 360 / max(1, img.width))
            cimg = ctk.CTkImage(light_image=img, size=(int(img.width * scale), int(img.height * scale)))
            ctk.CTkLabel(self, image=cimg, text="").pack(pady=6)
        except Exception:
            ctk.CTkLabel(self, text="[CAPTCHA image - see browser window]", text_color="gray").pack(pady=14)
        self.entry = ctk.CTkEntry(self, width=220, font=ctk.CTkFont(size=18), justify="center")
        self.entry.pack(pady=8)
        self.entry.bind("<Return>", lambda e: self._ok())
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(pady=10)
        ctk.CTkButton(bar, text="Login", command=self._ok, width=110).pack(side="left", padx=6)
        ctk.CTkButton(bar, text="Cancel", command=self.destroy, width=110, fg_color="gray55").pack(side="left", padx=6)
        ctk.CTkLabel(self, text="The CAPTCHA is typed by you; the app never solves it automatically.",
                     text_color="gray", font=ctk.CTkFont(size=11)).pack()
        self.after(120, self.entry.focus_force)
        try:
            parent.deiconify()
            self.lift()
            self.bell()          # audible cue so the next CAPTCHA is noticed at once
        except Exception:
            pass
        self.grab_set()
        self.wait_window()

    def _ok(self) -> None:
        v = self.entry.get().strip()
        if v:
            self.result = v
            self.destroy()


class ManualStepDialog(ctk.CTkToplevel):
    def __init__(self, parent, title: str, message: str, buttons=("Done", "Skip")):
        super().__init__(parent)
        self.title(title)
        self.result = "Skip"
        _center(self, parent, 560, 330)
        self.attributes("-topmost", True)
        ctk.CTkLabel(self, text="⚠  " + title, font=ctk.CTkFont(size=16, weight="bold"),
                     text_color="#C55A11").pack(padx=16, pady=(14, 4), anchor="w")
        box = ctk.CTkTextbox(self, height=170, wrap="word")
        box.pack(fill="both", expand=True, padx=16, pady=6)
        box.insert("1.0", message)
        box.configure(state="disabled")
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(pady=10)
        colors = {"Done": None, "Skip": "gray55", "Stop all": "#C00000"}
        for b in buttons:
            kw = {"fg_color": colors[b]} if colors.get(b) else {}
            ctk.CTkButton(bar, text=b, width=120, command=lambda x=b: self._done(x), **kw).pack(side="left", padx=6)
        self.protocol("WM_DELETE_WINDOW", lambda: self._done("Skip"))
        self.grab_set()
        self.wait_window()

    def _done(self, v: str) -> None:
        self.result = v
        self.destroy()


class ClientDialog(ctk.CTkToplevel):
    """Add / edit a client directly in the application database."""

    FIELDS = [("client_code", "Client ID"), ("name", "Client Name"), ("tan", "TAN"), ("user_id", "TRACES User ID"),
              ("password", "Password"), ("default_fy", "Default Financial Year"),
              ("form131_statements", "Form 131 statement types (26Q,27Q)"), ("notes", "Notes")]

    def __init__(self, parent, row=None, existing_codes: set[str] = frozenset(), existing_tans: set[str] = frozenset()):
        super().__init__(parent)
        self.title("Edit client" if row else "Add client")
        self.result: Optional[dict] = None
        self.row = row
        self.codes = set(existing_codes)
        self.tans = set(existing_tans)
        _center(self, parent, 520, 600)
        frm = ctk.CTkFrame(self, fg_color="transparent")
        frm.pack(fill="both", expand=True, padx=18, pady=12)
        self.e: dict[str, ctk.CTkEntry] = {}
        for i, (k, label) in enumerate(self.FIELDS):
            ctk.CTkLabel(frm, text=label, anchor="w").grid(row=i, column=0, sticky="w", pady=4)
            ent = ctk.CTkEntry(frm, width=300, show="•" if k == "password" else "")
            ent.grid(row=i, column=1, pady=4, sticky="ew")
            if row is not None and k != "password":
                ent.insert(0, row[k] or "")
            self.e[k] = ent
        if row is not None:
            self.e["client_code"].configure(state="disabled")
            self.e["password"].configure(placeholder_text="(unchanged)")
        n = len(self.FIELDS)
        self.v_active = tk.BooleanVar(value=bool(row["active"]) if row is not None else True)
        self.v130 = tk.BooleanVar(value=bool(row["form130"]) if row is not None else True)
        self.v131 = tk.BooleanVar(value=bool(row["form131"]) if row is not None else True)
        self.v133 = tk.BooleanVar(value=bool(row["form133"]) if row is not None else False)
        ctk.CTkCheckBox(frm, text="Active", variable=self.v_active).grid(row=n, column=1, sticky="w", pady=3)
        ctk.CTkCheckBox(frm, text="Download Form 130", variable=self.v130).grid(row=n + 1, column=1, sticky="w", pady=3)
        ctk.CTkCheckBox(frm, text="Download Form 131", variable=self.v131).grid(row=n + 2, column=1, sticky="w", pady=3)
        ctk.CTkCheckBox(frm, text="Download Form 133 (TCS)", variable=self.v133).grid(row=n + 3, column=1, sticky="w", pady=3)
        ctk.CTkLabel(frm, text="Note: re-importing the Excel master overwrites these values for the same Client ID.",
                     text_color="gray", wraplength=460, font=ctk.CTkFont(size=11)).grid(
            row=n + 4, column=0, columnspan=2, pady=8)
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(pady=8)
        ctk.CTkButton(bar, text="Save", command=self._save).pack(side="left", padx=6)
        ctk.CTkButton(bar, text="Cancel", fg_color="gray55", command=self.destroy).pack(side="left", padx=6)
        self.grab_set()
        self.wait_window()

    def _save(self) -> None:
        v = {k: e.get().strip() for k, e in self.e.items()}
        if self.row is not None:
            v["client_code"] = self.row["client_code"]
        v["tan"] = v["tan"].upper()
        errs = []
        for k, label in (("client_code", "Client ID"), ("name", "Client Name"), ("tan", "TAN"), ("user_id", "User ID")):
            if not v[k]:
                errs.append(f"{label} is required")
        if v["tan"] and not TAN_RE.match(v["tan"]):
            errs.append("TAN must be in format AAAA99999A")
        if self.row is None and v["client_code"] in self.codes:
            errs.append("Client ID already exists")
        if v["tan"] in self.tans:
            errs.append("TAN already belongs to another client")
        if self.row is None and not v["password"]:
            errs.append("Password is required for a new client")
        if v["default_fy"]:
            try:
                v["default_fy"] = years.normalize(v["default_fy"])
            except ValueError as e:
                errs.append(str(e))
        if errs:
            messagebox.showerror("Check client details", "\n".join(errs), parent=self)
            return
        v.update(active=int(self.v_active.get()), form130=int(self.v130.get()), form131=int(self.v131.get()),
                 form133=int(self.v133.get()))
        self.result = v
        self.destroy()
