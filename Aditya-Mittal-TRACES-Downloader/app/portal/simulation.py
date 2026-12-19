"""Offline TRACES simulator.

Lets staff learn the application and lets the full pipeline (requests,
pending tracking, downloads, conversion, filing, reports) be tested without
touching the real portal. Behaviour:

* login asks for a CAPTCHA through the normal dialog (any non-empty text
  works, "wrong" simulates a bad CAPTCHA); a user id containing "BAD" fails.
* requests for FY 2022-23 Q1 return "no data"; KYC is required unless a token
  is stored, in which case it is auto-accepted.
* a request becomes Available after ``ready_after_s`` seconds.
"""
from __future__ import annotations

import io
import json
import random
import time
import zipfile
from pathlib import Path
from typing import Optional

from .. import paths, years
from .base import (CaptchaError, Interaction, LoginError, NoDataError, PortalError, RequestOutcome,
                   RequestRow, UserAbort)

_STATE = paths.DATA_DIR / "simulator_state.json"


def _png_captcha() -> bytes:
    # 1x1 transparent PNG - the dialog shows a placeholder label in simulation mode
    return bytes.fromhex(
        "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
        "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082")


class SimulatedPortal:
    def __init__(self, settings, selectors=None, stop_check=None, ready_after_s: float = 0,
                 flaky: float = 0.0, auto_captcha: bool = False):
        self.s = settings
        self.ready_after_s = ready_after_s
        self.flaky = flaky
        self.auto_captcha = auto_captcha
        self.tan: Optional[str] = None
        self.state = self._load()

    def _load(self) -> dict:
        try:
            return json.loads(_STATE.read_text())
        except Exception:
            return {"requests": {}, "seq": 4100000}

    def _save(self) -> None:
        _STATE.parent.mkdir(parents=True, exist_ok=True)
        _STATE.write_text(json.dumps(self.state))

    def open(self) -> None: ...

    # isolated per-client sessions (mirrors TracesPortal)
    def new_session(self, key) -> None:
        self._sessions = getattr(self, "_sessions", {})
        self._sessions[key] = None
        self._cur = key
        self.tan = None

    def use_session(self, key) -> None:
        self._cur = key
        self.tan = self._sessions.get(key)

    def close_session(self, key) -> None:
        getattr(self, "_sessions", {}).pop(key, None)

    def close(self) -> None: ...

    def screenshot(self, name: str) -> Optional[Path]:
        return None

    def login(self, user_id: str, password: str, tan: str, ui: Interaction, context: str) -> None:
        time.sleep(0.2)
        code = "sim" if self.auto_captcha else ui.ask_captcha(_png_captcha(), context + "\n(SIMULATION - type anything)")
        if code is None:
            raise UserAbort("CAPTCHA cancelled")
        if code.strip().lower() == "wrong":
            raise CaptchaError("Incorrect CAPTCHA (simulated)")
        if "BAD" in user_id.upper() or not password:
            raise LoginError("Invalid User ID / Password (simulated)")
        self.tan = tan
        if getattr(self, "_sessions", None) is not None and getattr(self, "_cur", None) in self._sessions:
            self._sessions[self._cur] = tan

    def logout(self) -> None:
        self.tan = None

    def request_certificate(self, pf: years.PortalForm, quarter: str, kyc: Optional[dict],
                            ui: Interaction, context: str) -> RequestOutcome:
        time.sleep(0.2)
        if self.flaky and random.random() < self.flaky:
            raise PortalError("Simulated network timeout")
        if pf.year == "2022-23" and quarter == "Q1":
            raise NoDataError("No statement filed for the selected period (simulated)")
        if not (kyc and kyc.get("token_no")):
            choice = ui.ask_manual("KYC validation required (simulation)",
                                   f"{context}\n{pf.portal_name} {pf.year} {quarter} {pf.statement}\n\n"
                                   "In live mode you would complete KYC in the browser now.",
                                   ("Done", "Skip", "Stop all"))
            if choice == "Stop all":
                raise UserAbort("Stopped")
            if choice != "Done":
                from .base import ManualAttention
                raise ManualAttention("KYC skipped by user")
        self.state["seq"] += 1
        rn = str(self.state["seq"])
        self.state["requests"][rn] = {"tan": self.tan, "t": time.time(), "form": pf.portal_name,
                                      "fy": pf.year, "q": quarter, "st": pf.statement}
        self._save()
        return RequestOutcome(rn, "Request submitted (simulated)")

    def list_requests(self) -> list[RequestRow]:
        out = []
        for rn, r in self.state["requests"].items():
            if r["tan"] != self.tan:
                continue
            st = "Available" if time.time() - r["t"] >= self.ready_after_s else "Submitted"
            out.append(RequestRow(rn, st, f"{r['form']} {r['fy']} {r['q']} {r['st']}"))
        return out

    def download(self, request_no: str, dest: Path) -> Path:
        r = self.state["requests"].get(request_no)
        if not r:
            raise PortalError("Unknown request")
        dest.mkdir(parents=True, exist_ok=True)
        target = dest / f"{r['tan']}_{request_no}.zip"
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            for i in range(1, random.randint(2, 4)):
                z.writestr(f"SIMPAN{i:04d}X_{r['form'].replace(' ', '')}.txt",
                           f"Simulated certificate {i} for {r['tan']} {r['fy']} {r['q']}")
        target.write_bytes(buf.getvalue())
        return target
