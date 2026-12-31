"""Read text from a downloaded ICAI report on this computer."""

import sys
from pathlib import Path


def extract_report(path):
    from pypdf import PdfReader

    if not 0 < path.stat().st_size <= 10 * 1024 * 1024:
        raise ValueError("ICAI report size is outside the supported range")
    with path.open("rb") as file:
        reader = PdfReader(file, strict=True)
        if not 1 <= len(reader.pages) <= 25:
            raise ValueError("ICAI report page count is outside the supported range")
        text = "\n\f\n".join(page.extract_text() for page in reader.pages).strip()
    if not 0 < len(text) <= 50_000:
        raise ValueError("ICAI report text is outside the supported range")
    return text


if __name__ == "__main__":
    sys.stdout.buffer.write(extract_report(Path(sys.argv[1])).encode("utf-8"))
