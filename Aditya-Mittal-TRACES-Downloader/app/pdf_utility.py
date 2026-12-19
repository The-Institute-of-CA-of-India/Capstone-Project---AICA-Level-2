"""Drives the official TRACES "PDF Generation Utility" (V3.0, Windows, Flutter app).

TRACES delivers certificates as a password-protected ZIP holding a data .txt file.
Only the department's utility turns that data into the official Form 131 / 133 PDFs,
so this module operates the utility's window exactly as a person would. It was mapped
on the real utility on 9 Dec 2026:

    Start screen      "Get Started"
    Form screen       "Select Form Type"  -> "Form no. 131" / "Form no. 133"
                      "Browse File"       -> standard Windows *Open* dialog (File name + Open)
                      "Enter password"    -> TAN in capitals
                      "Browse"            -> standard Windows *Select Folder* dialog (Folder + Select Folder)
                      "Generate PDF WITHOUT Digital Signature"
                      "Proceed"
    Result screen     "File Downloaded Successfully!"  /  "Generate Another PDF"
    Output            <folder>/<form>_<deductor PAN>_<Qtr>_<year>/<form>_<deductee PAN>_<Qtr>_<year>.pdf

The PDFs are then moved up into the period folder so they sit directly in, e.g.,
"<Client>_<TAN>/TY 2026-27/Q1/Form 131/".

Windows UI Automation (pywinauto, "uia" backend) is used, which reads the labels the
Flutter app publishes for accessibility. Every label lives in UTILITY_LABELS so it can be
adjusted if TRACES ships a new utility version. If any step fails, ConversionNeedsUser is
raised and the engine leaves the task for the person (the ZIP is kept).
"""
from __future__ import annotations

import os
import re
import shutil
import sys
import time
import zipfile
from pathlib import Path
from typing import Optional

from . import paths
from .log_setup import log

UTILITY_LABELS = {
    "window_title": r"^PDF_Generation_Utility$|PDF Generation Utility",
    "get_started": r"^Get Started",
    "generate_another": r"^Generate Another PDF",
    # the drop-down is the BUTTON 'Select the form type' (or 'Form no. 1xx' once chosen); the caption
    # above it reads 'Select Form Type *' and must not be clicked instead
    "form_combo": r"^Select the form type$|^Form no\. \d+$",
    "form_option": r"^Form no\. {form}$",
    "browse_file": r"^Browse File$|Drag & Drop or Browse File",
    "password": r"Enter password",
    "browse_folder": r"^Browse$",
    "without_dsc": r"Generate PDF WITHOUT Digital Signature",
    "with_dsc": r"Generate PDF WITH Digital Signature",
    "proceed": r"^Proceed",
    # NOT 'PDF.*generated': the radio buttons read 'PDF generated with this selection will be ...'
    "success": r"File Downloaded Successfully|PDFs? (has|have) been generated|generated successfully|"
               r"Digital signature process completed",
    "errors": r"Incorrect Password|Form type validation failed|Could not identify form type|"
              r"Please upload a \.zip|Error reading file|Location cannot be empty",
    "open_dialog": r"^Open$",
    "folder_dialog": r"^Select Folder$",
}


class ConversionNeedsUser(Exception):
    """The utility could not be driven automatically - the person must convert this ZIP."""


# ---------------------------------------------------------------------------------- locating
def app_root() -> Path:
    """Folder that holds main.py / the EXE (where the 'tools' folder lives)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def find_utility(settings) -> Optional[Path]:
    """Configured path, else tools/pdf_utility/pdf_generation_utility.exe, else unpack the
    TRACES download (tools/TRACESPDFUtility*.zip) there automatically."""
    configured = (settings.get("pdf_utility_exe") or "").strip()
    if configured and Path(configured).is_file():
        return Path(configured)
    for tools in (app_root() / "tools", paths.DATA_DIR / "tools"):
        exe = tools / "pdf_utility" / "pdf_generation_utility.exe"
        if exe.is_file():
            return exe
        for z in sorted(tools.glob("TRACESPDFUtility*.zip"), reverse=True):
            try:
                _extract_utility(z, tools / "pdf_utility")
            except Exception as exc:  # pragma: no cover
                log.warning("Could not unpack %s: %s", z.name, exc)
                continue
            if exe.is_file():
                log.info("Unpacked TRACES PDF utility from %s", z.name)
                return exe
    return None


def _extract_utility(zip_path: Path, dest: Path) -> None:
    """The TRACES ZIP stores paths with backslashes; normalise them while extracting."""
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        for info in z.infolist():
            name = info.filename.replace("\\", "/")
            if name.endswith("/") or ".." in name.split("/"):
                continue
            target = dest / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out)


def flatten_pdfs(folder: Path) -> int:
    """Move PDFs the utility put in its own sub-folder up into `folder`. Returns PDF count."""
    folder = Path(folder)
    for sub in [p for p in folder.iterdir() if p.is_dir() and not p.name.startswith("_")] if folder.exists() else []:
        for pdf in sub.rglob("*.pdf"):
            target = folder / pdf.name
            if target.exists():
                target.unlink()
            shutil.move(str(pdf), str(target))
        try:
            if not any(sub.rglob("*")):
                shutil.rmtree(sub)
        except OSError:
            pass
    return len(list(folder.glob("*.pdf"))) if folder.exists() else 0


def zip_form(zip_path: Path) -> str:
    """'131' / '133' from the TRACES file name (…_FORM131_2026_Q1_…)."""
    m = re.search(r"FORM\s*(\d{3})", Path(zip_path).name, re.I)
    return m.group(1) if m else "131"


# ---------------------------------------------------------------------------------- driver
class TracesPdfUtility:
    def __init__(self, exe: Path, step_timeout: float = 30):
        self.exe = Path(exe)
        self.t = step_timeout
        self.app = None
        self.win = None

    # -- plumbing ------------------------------------------------------------------
    def _imports(self):
        if not sys.platform.startswith("win"):
            raise ConversionNeedsUser("The TRACES PDF utility runs on Windows only")
        sys.coinit_flags = 2  # apartment-threaded COM for UI Automation in a worker thread
        try:
            import comtypes  # noqa: F401
            try:
                comtypes.CoInitializeEx(comtypes.COINIT_APARTMENTTHREADED)
            except OSError:
                pass
            import pywinauto  # noqa: F401
        except ImportError as exc:
            raise ConversionNeedsUser("pywinauto is not installed (pip install pywinauto)") from exc

    def open(self) -> None:
        self._imports()
        from pywinauto import Application, Desktop

        L = UTILITY_LABELS
        try:
            self.app = Application(backend="uia").connect(path=str(self.exe), timeout=2)
        except Exception:
            try:
                self.app = Application(backend="uia").start(f'"{self.exe}"', work_dir=str(self.exe.parent))
            except Exception as exc:
                self.app = None
                raise ConversionNeedsUser(f"PDF utility could not be started ({str(exc).splitlines()[-1][:160]})") from exc
        deadline = time.time() + 40
        while time.time() < deadline:
            try:
                self.win = self.app.window(title_re=L["window_title"])
                self.win.wait("exists ready", timeout=2)
                break
            except Exception:
                time.sleep(1)
        else:
            raise ConversionNeedsUser("PDF utility window did not open")
        try:
            self.win.maximize()
        except Exception:
            pass
        self.win.set_focus()

    def close(self) -> None:
        try:
            if self.app:
                self.app.kill(soft=True)
        except Exception:
            pass
        self.app = self.win = None

    def _find(self, pattern: str, timeout: Optional[float] = None, control_type: Optional[str] = None,
              root=None, offscreen: bool = False):
        """First element whose label matches. With offscreen=True an element scrolled out of the
        window (e.g. 'Proceed' at the bottom of the form) is returned too; visible ones come first."""
        root = root or self.win
        deadline = time.time() + (self.t if timeout is None else timeout)
        rx = re.compile(pattern, re.I)
        while True:
            hidden = None
            try:
                for el in root.descendants(control_type=control_type) if control_type else root.descendants():
                    # the utility's labels sometimes carry double spaces ('Drag & Drop or  Browse File')
                    name = re.sub(r"\s+", " ", el.window_text() or el.element_info.name or "").strip()
                    if name and rx.search(name):
                        if el.is_visible():
                            return el
                        hidden = hidden or el
            except Exception:
                pass
            if offscreen and hidden is not None:
                return hidden
            if time.time() >= deadline:
                return None
            time.sleep(0.5)

    def _viewport(self) -> tuple:
        """(left, top, right, bottom) of the part of the utility where the form scrolls. The header
        and the india.gov.in footer band stay fixed on top of it, so an element under the footer is
        not clickable even though it lies inside the window."""
        w = self.win.rectangle()
        box = (w.left + 8, w.top + 60, w.right - 8, w.bottom - 8)
        try:
            for g in self.win.descendants(control_type="Group"):
                r = g.rectangle()
                if (r.width() >= 0.9 * w.width() and 100 < r.top - w.top < 450
                        and r.bottom < w.bottom - 20 and r.height() > 200):
                    return (max(box[0], r.left), r.top, min(box[2], r.right), r.bottom)
        except Exception:
            pass
        return box

    def _on_screen(self, el) -> bool:
        """True when the element's centre lies inside the visible form area (so a mouse click lands
        on it - never on the footer, the taskbar or another program below the window)."""
        try:
            r = el.rectangle()
            left, top, right, bottom = self._viewport()
            cx, cy = (r.left + r.right) // 2, (r.top + r.bottom) // 2
            return r.width() > 0 and left < cx < right and top + 10 < cy < bottom - 10
        except Exception:
            return False

    def _scroll_to(self, el) -> bool:
        """The form is taller than the window: scroll it (mouse wheel over the form) until the
        element is in the visible form area."""
        from pywinauto import mouse

        for _ in range(20):
            if self._on_screen(el):
                return True
            try:
                r = el.rectangle()
                left, top, right, bottom = self._viewport()
                below = (r.top + r.bottom) // 2 >= bottom - 10
                mouse.scroll(coords=((left + right) // 2, (top + bottom) // 2), wheel_dist=-2 if below else 2)
            except Exception:
                return False
            time.sleep(0.5)
        return self._on_screen(el)

    def _click(self, pattern: str, what: str, timeout: Optional[float] = None, control_type: Optional[str] = None):
        el = self._find(pattern, timeout, control_type, offscreen=True)
        if el is None:
            raise ConversionNeedsUser(f"PDF utility: '{what}' not found")
        on_screen = self._scroll_to(el)
        if el.element_info.control_type == "Button":
            try:
                el.invoke()
                time.sleep(0.8)
                return el
            except Exception:
                pass
        # cards (the DSC choice), links and texts need a real click - only inside the visible form
        # area, so the click can never land outside the utility (it once hit the taskbar's Copilot)
        if not on_screen:
            raise ConversionNeedsUser(f"PDF utility: '{what}' could not be scrolled into view")
        try:
            self.win.set_focus()
        except Exception:
            pass
        el.click_input()
        time.sleep(0.8)
        return el

    def _dialog(self, title_re: str, timeout: float = 15):
        from pywinauto import Desktop

        deadline = time.time() + timeout
        while time.time() < deadline:
            for w in Desktop(backend="uia").windows():
                try:
                    if re.search(title_re, w.window_text() or "") and w.process_id() == self.app.process:
                        return w
                except Exception:
                    continue
            # dialogs are usually children of the main window
            try:
                d = self.win.child_window(title_re=title_re, control_type="Window")
                if d.exists(timeout=0.5):
                    return d
            except Exception:
                pass
            time.sleep(0.5)
        return None

    def _fill_dialog(self, title_re: str, edit_name_re: str, value: str, ok_name_re: str, what: str,
                     enter: bool = False) -> None:
        dlg = self._dialog(title_re)
        if dlg is None:
            raise ConversionNeedsUser(f"PDF utility: {what} dialog did not open")
        edit = None
        for e in dlg.descendants(control_type="Edit"):
            if re.search(edit_name_re, e.element_info.name or "", re.I):
                edit = e
                break
        if edit is None:
            raise ConversionNeedsUser(f"PDF utility: text box in {what} dialog not found")
        edit.set_edit_text(value)
        time.sleep(0.4)
        if enter:
            from pywinauto import keyboard
            try:
                edit.set_focus()
                keyboard.send_keys("{ENTER}")
            except Exception:
                pass
            time.sleep(1.5)
            if self._dialog(title_re, timeout=1.5) is None:
                return
        ok = None
        for b in dlg.descendants(control_type="Button"):
            if re.search(ok_name_re, b.element_info.name or "", re.I):
                ok = b
                break
        if ok is None:
            raise ConversionNeedsUser(f"PDF utility: confirm button in {what} dialog not found")
        ok.invoke() if hasattr(ok, "invoke") else ok.click_input()
        time.sleep(1.0)
        if self._dialog(title_re, timeout=1.5) is not None:
            # 'Select Folder' with a full path sometimes just navigates there - confirm again
            try:
                ok.invoke()
            except Exception:
                pass
            time.sleep(1.0)

    def _type_into(self, pattern: str, text: str, what: str) -> None:
        from pywinauto import keyboard

        el = self._find(pattern, control_type="Edit", offscreen=True) or self._find(pattern, offscreen=True)
        if el is None:
            raise ConversionNeedsUser(f"PDF utility: '{what}' box not found")
        if not self._scroll_to(el):
            raise ConversionNeedsUser(f"PDF utility: '{what}' box could not be scrolled into view")
        el.click_input()
        keyboard.send_keys("^a{BACKSPACE}", pause=0.02)
        keyboard.send_keys(text, with_spaces=True, pause=0.03)
        time.sleep(0.4)

    # -- one conversion ----------------------------------------------------------------
    def convert(self, zip_path: Path, tan: str, out_dir: Path, timeout: float = 600,
                dsc: bool = False, ui=None) -> int:
        L = UTILITY_LABELS
        zip_path, out_dir = Path(zip_path).resolve(), Path(out_dir).resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
        tan = tan.strip().upper()
        form = zip_form(zip_path)
        before = {p.resolve() for p in out_dir.rglob("*.pdf")}

        # back to the input form, whatever screen the utility is on
        if self._find(L["generate_another"], timeout=1):
            self._click(L["generate_another"], "Generate Another PDF")
        if self._find(L["get_started"], timeout=2):
            self._click(L["get_started"], "Get Started")

        self._click(L["form_combo"], "Select Form Type", control_type="Button")
        self._click(L["form_option"].format(form=form), f"Form no. {form}", timeout=8, control_type="Button")
        self._click(L["browse_file"], "Browse File")
        self._fill_dialog(L["open_dialog"], r"File name", str(zip_path), r"^Open$", "Open file", enter=True)
        self._type_into(L["password"], tan, "Enter password")
        self._click(L["browse_folder"], "Browse (Save to Folder)", control_type=None)
        self._fill_dialog(L["folder_dialog"], r"^Folder", str(out_dir), r"^Select Folder$", "Select Folder")
        if dsc:
            self._click(L["with_dsc"], "Generate PDF WITH Digital Signature")
            self._click(L["proceed"], "Proceed")
            # The DSC and its token PIN are chosen/typed by the person in the utility - never by the app.
            if ui is None:
                raise ConversionNeedsUser("DSC signing needs the user - run this client on its own")
            try:
                self.win.set_focus()
            except Exception:
                pass
            choice = ui.ask_manual(
                "Sign PDFs with your DSC",
                f"{zip_path.name}\n\nThe TRACES PDF utility is open and waiting for your digital signature.\n"
                "1. Choose your DSC (token / certificate store) in the utility.\n"
                "2. Type the token PIN yourself in the utility.\n"
                "3. Wait for 'File Downloaded Successfully' or 'Digital signature process completed'.\n\n"
                "Then click Done here.", ("Done", "Skip"))
            if choice != "Done":
                raise ConversionNeedsUser("DSC signing skipped by user")
        else:
            self._click(L["without_dsc"], "Generate PDF WITHOUT Digital Signature")
            self._click(L["proceed"], "Proceed")

        deadline = time.time() + timeout
        err_rx = re.compile(L["errors"], re.I)
        while time.time() < deadline:
            if self._find(L["success"], timeout=1):
                break
            for el in self.win.descendants():
                txt = el.window_text() or ""
                if txt and err_rx.search(txt):
                    raise ConversionNeedsUser(f"PDF utility reported: {txt[:150]}")
            time.sleep(1)
        else:
            raise ConversionNeedsUser("PDF utility did not finish in time")
        time.sleep(1)
        n = flatten_pdfs(out_dir)
        new = {p.resolve() for p in out_dir.rglob("*.pdf")} - before
        log.info("PDF utility: %s -> %d new PDF(s)", zip_path.name, len(new))
        try:
            self._click(L["generate_another"], "Generate Another PDF", timeout=3)
        except ConversionNeedsUser:
            pass
        return n


_shared: Optional[TracesPdfUtility] = None


def convert_with_utility(settings, zip_path: Path, tan: str, out_dir: Path, dsc: bool = False,
                         ui=None) -> int:
    """Convert one ZIP; keeps the utility open between calls for speed."""
    global _shared
    exe = find_utility(settings)
    if not exe:
        raise ConversionNeedsUser("TRACES PDF Generation Utility not found - put the TRACES download "
                                  "(TRACESPDFUtility-*.zip) in the 'tools' folder or set its path in Settings")
    for attempt in (1, 2):
        try:
            if _shared is None or _shared.exe != exe or _shared.app is None:
                _shared = TracesPdfUtility(exe)
                _shared.open()
            return _shared.convert(zip_path, tan, out_dir,
                                   timeout=float(settings.get("converter_timeout_min") or 10) * 60, dsc=dsc, ui=ui)
        except ConversionNeedsUser as exc:
            if attempt == 2 or "skipped" in str(exc) or "needs the user" in str(exc):
                raise
            log.warning("PDF utility step failed - restarting the utility and trying once more")
            if _shared:
                _shared.close()
            _shared = None
    return 0


def shutdown() -> None:
    global _shared
    if _shared:
        _shared.close()
    _shared = None


def dump_controls(settings) -> Path:
    """Diagnostics: write the utility's accessible control tree to the logs folder."""
    exe = find_utility(settings)
    if not exe:
        raise ConversionNeedsUser("PDF utility not found")
    u = TracesPdfUtility(exe)
    u.open()
    out = paths.LOG_DIR / f"pdf_utility_controls_{time.strftime('%Y%m%d_%H%M%S')}.txt"
    lines = []
    for screen in ("start", "form"):
        lines.append(f"===== {screen} screen =====")
        for el in u.win.descendants():
            try:
                lines.append(f"{el.element_info.control_type:<14} | {el.element_info.name!r}")
            except Exception:
                continue
        if screen == "start" and u._find(UTILITY_LABELS["get_started"], timeout=2):
            u._click(UTILITY_LABELS["get_started"], "Get Started")
    out.write_text("\n".join(lines), encoding="utf-8")
    u.close()
    return out
