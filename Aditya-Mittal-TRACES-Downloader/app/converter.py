"""PDF generation using the official TRACES PDF Converter / Generation Utility.

TRACES delivers certificates as a password-protected ZIP that only the
department's Java utility turns into PDFs (input password = TAN in capitals;
the resulting PDFs open with the TAN too). The utility is downloaded by the
user from TRACES (Downloads > Requested Downloads > "TRACES PDF Converter").

Modes
-----
assisted : open the utility for the user and list exactly which ZIP to pick,
           which password to type and which output folder to choose. The app
           then picks the PDFs up automatically from that folder
           (REFRESH STATUS or "Scan for converted PDFs").
cli      : for utility builds / signing tools that accept command-line
           arguments; configure ``converter_cli_template`` with placeholders
           {java} {jar} {zip} {password} {out}.
off      : only download ZIPs.
The ZIP is never opened or decrypted by this application itself.
"""
from __future__ import annotations

import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from . import organizer
from .log_setup import log


class ConversionResult:
    def __init__(self, pdf_count: int = 0, needs_user: bool = False, message: str = ""):
        self.pdf_count = pdf_count
        self.needs_user = needs_user
        self.message = message


def java_ok(settings) -> bool:
    java = settings.get("java_path") or "java"
    return bool(shutil.which(java) or Path(java).exists())


def converter_ready(settings) -> tuple[bool, str]:
    mode = settings.get("converter_mode")
    if mode == "off":
        return False, "PDF conversion is switched off in Settings"
    if mode == "utility":
        from . import pdf_utility
        if pdf_utility.find_utility(settings):
            return True, ""
        return False, ("TRACES PDF Generation Utility not found - put TRACESPDFUtility-*.zip from TRACES "
                       "(Downloads > PDF Generation Utility) in the 'tools' folder, or set its path in Settings")
    jar = settings.get("converter_jar")
    if not jar or not Path(jar).exists():
        return False, "TRACES PDF Converter .jar not configured (Settings > PDF conversion)"
    if not java_ok(settings):
        return False, "Java runtime not found - install Java or set its path in Settings"
    if mode == "cli" and not settings.get("converter_cli_template"):
        return False, "CLI mode selected but no command template configured"
    return True, ""


_launched: subprocess.Popen | None = None


def launch_utility(settings) -> bool:
    """Open the official utility window (assisted mode). Re-uses an open one."""
    global _launched
    ok, why = converter_ready(settings)
    if not ok:
        log.warning(why)
        return False
    if _launched and _launched.poll() is None:
        return True
    if settings.get("converter_mode") == "utility":
        from . import pdf_utility
        exe = pdf_utility.find_utility(settings)
        try:
            _launched = subprocess.Popen([str(exe)], cwd=str(exe.parent))
        except OSError as exc:
            log.warning("Could not open the TRACES PDF Generation Utility: %s", exc)
            return False
        log.info("Opened TRACES PDF Generation Utility")
        return True
    jar = Path(settings.get("converter_jar"))
    flags = 0x08000000 if sys.platform.startswith("win") else 0  # CREATE_NO_WINDOW for console
    _launched = subprocess.Popen([settings.get("java_path") or "java", "-jar", str(jar)],
                                 cwd=str(jar.parent), creationflags=flags)
    log.info("Opened TRACES PDF utility: %s", jar.name)
    return True


def convert(settings, zip_path: Path, tan: str, out_dir: Path, dsc: bool = False, ui=None) -> ConversionResult:
    mode = settings.get("converter_mode")
    ok, why = converter_ready(settings)
    if not ok:
        return ConversionResult(0, True, why)
    if mode == "utility":
        from . import pdf_utility
        try:
            n = pdf_utility.convert_with_utility(settings, zip_path, tan, out_dir, dsc=dsc, ui=ui)
            return ConversionResult(n, n == 0, "" if n else "PDF utility produced no PDF files")
        except Exception as exc:   # ConversionNeedsUser, or any automation error: never crash the run
            if not isinstance(exc, pdf_utility.ConversionNeedsUser):
                log.warning("PDF utility automation error: %s", exc)
            return ConversionResult(0, True, f"{exc}. Convert manually: utility > Form type, ZIP={zip_path.name}, "
                                             f"password=TAN in capitals, Save to Folder={out_dir}")
    if mode == "assisted":
        return ConversionResult(0, True,
                                f"Convert with TRACES utility: ZIP={zip_path.name}, password=TAN, "
                                f"output folder={out_dir}")
    # cli
    tmp = Path(tempfile.mkdtemp(prefix="traces_pdf_"))
    # the TAN is the ZIP password but not a secret (it is printed on every certificate): it is not
    # registered for redaction, which would mask the client in every later log line
    tpl = settings.get("converter_cli_template")
    cmd = tpl.format(java=settings.get("java_path") or "java", jar=settings.get("converter_jar"),
                     zip=str(zip_path), password=tan.upper(), out=str(tmp))
    try:
        proc = subprocess.run(shlex.split(cmd, posix=not sys.platform.startswith("win")),
                              capture_output=True, text=True,
                              timeout=int(settings.get("converter_timeout_min") or 20) * 60)
        if proc.returncode != 0:
            return ConversionResult(0, True, f"Converter exit code {proc.returncode}: "
                                             f"{(proc.stderr or proc.stdout)[-300:]}")
        n = organizer.collect_pdfs(tmp, out_dir)
        return ConversionResult(n, n == 0, "" if n else "Converter produced no PDF files")
    except subprocess.TimeoutExpired:
        return ConversionResult(0, True, "Converter timed out")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def simulate_convert(zip_path: Path, out_dir: Path) -> ConversionResult:
    """Simulation mode: produce small placeholder PDFs (one per file in the ZIP)."""
    import zipfile

    out_dir.mkdir(parents=True, exist_ok=True)
    n = 0
    with zipfile.ZipFile(zip_path) as z:
        for name in z.namelist():
            stem = Path(name).stem
            text = f"SIMULATED CERTIFICATE {stem}"
            pdf = _minimal_pdf(text)
            (out_dir / f"{stem}.pdf").write_bytes(pdf)
            n += 1
    return ConversionResult(n, False, "simulated")


def _minimal_pdf(text: str) -> bytes:
    text = text.replace("(", "[").replace(")", "]")
    stream = f"BT /F1 14 Tf 72 720 Td ({text}) Tj ET".encode()
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
            b"/Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out = b"%PDF-1.4\n"
    offs = []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for off in offs:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
    return out
