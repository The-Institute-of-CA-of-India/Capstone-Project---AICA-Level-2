"""
document_processor.py
=====================
Reads the appeal documents uploaded by the user (PDF, DOCX, TXT) and turns
them into a simple list of "pages".

Every page is a small dictionary:

    {
        "doc":      "Paper_Book.pdf",      # original file name
        "category": "Paper book",          # category chosen by the user
        "page":     12,                    # PDF page number (1-based)
        "text":     "....",                # extracted text
    }

Keeping the file name and page number with every page lets the AI (and the
Python fact checker) cite the exact source, e.g.

    [DOCUMENT: Paper_Book.pdf | PDF PAGE: 12]

Nothing in this module calls the AI or the internet.
"""

from __future__ import annotations

import io
import re

import pymupdf as fitz  # PyMuPDF (imported under its classic name "fitz")
from docx import Document

# Categories offered in the upload screen.
DOCUMENT_CATEGORIES = [
    "Assessment order",
    "CIT(A) order",
    "Grounds of appeal",
    "Statement of facts",
    "Written submissions",
    "Paper book",
    "Bank statement",
    "Ledger account",
    "Loan confirmation",
    "Additional evidence application",
    "Supporting evidence",
    "Judicial precedent",
    "Other",
]

# Below this many characters a PDF page is treated as "probably scanned".
MIN_TEXT_CHARS = 25


def _clean(text: str) -> str:
    """Tidy extracted text: remove repeated blank lines and trailing spaces."""
    text = text.replace("\x00", " ")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def guess_category(filename: str) -> str:
    """Suggest a category from the file name (the user can change it)."""
    name = filename.lower()
    rules = [
        ("cit", "CIT(A) order"),
        ("appeal_order", "CIT(A) order"),
        ("assessment", "Assessment order"),
        ("ground", "Grounds of appeal"),
        ("statement_of_facts", "Statement of facts"),
        ("facts", "Statement of facts"),
        ("submission", "Written submissions"),
        ("paper", "Paper book"),
        ("bank", "Bank statement"),
        ("ledger", "Ledger account"),
        ("confirm", "Loan confirmation"),
        ("additional", "Additional evidence application"),
        ("rule_29", "Additional evidence application"),
        ("judgment", "Judicial precedent"),
        ("judgement", "Judicial precedent"),
    ]
    for key, cat in rules:
        if key in name:
            return cat
    return "Other"


def extract_pdf(data: bytes, filename: str, category: str) -> tuple[list[dict], list[str]]:
    """Extract every page of a PDF. Returns (pages, warnings)."""
    pages, warnings, unreadable = [], [], []
    try:
        pdf = fitz.open(stream=data, filetype="pdf")
    except Exception as exc:  # corrupt or password-protected file
        return [], [f"{filename}: could not be opened as a PDF ({exc})."]
    if pdf.needs_pass:
        return [], [f"{filename}: the PDF is password protected. Please remove the password and upload again."]
    for index, page in enumerate(pdf, start=1):
        text = _clean(page.get_text("text"))
        if len(text) < MIN_TEXT_CHARS:
            unreadable.append(index)
        pages.append({"doc": filename, "category": category, "page": index, "text": text})
    pdf.close()
    if unreadable:
        if len(unreadable) == len(pages):
            warnings.append(
                f"{filename}: no readable text was found. It appears to be a scanned PDF. "
                "Please upload a searchable (OCR) PDF or paste the text manually."
            )
        else:
            warnings.append(
                f"{filename}: page(s) {', '.join(map(str, unreadable))} contain little or no "
                "readable text (possibly scanned images). Those pages are kept but may need "
                "to be pasted manually."
            )
    return pages, warnings


def extract_docx(data: bytes, filename: str, category: str) -> tuple[list[dict], list[str]]:
    """Word files have no fixed pages, so we split them into ~3,000 character 'parts'."""
    try:
        document = Document(io.BytesIO(data))
    except Exception as exc:
        return [], [f"{filename}: could not be read as a Word document ({exc})."]
    paragraphs = [p.text for p in document.paragraphs if p.text.strip()]
    for table in document.tables:
        for row in table.rows:
            paragraphs.append(" | ".join(cell.text.strip() for cell in row.cells))
    return _split_text("\n".join(paragraphs), filename, category), []


def extract_txt(data: bytes, filename: str, category: str) -> tuple[list[dict], list[str]]:
    text = data.decode("utf-8", errors="replace")
    return _split_text(text, filename, category), []


def _split_text(text: str, filename: str, category: str, size: int = 3000) -> list[dict]:
    """Split long plain text into numbered parts so it can be cited like pages."""
    text = _clean(text)
    if not text:
        return []
    parts, current = [], ""
    for para in text.split("\n"):
        if len(current) + len(para) > size and current:
            parts.append(current)
            current = ""
        current += para + "\n"
    if current.strip():
        parts.append(current)
    return [
        {"doc": filename, "category": category, "page": i, "text": part.strip()}
        for i, part in enumerate(parts, start=1)
    ]


def extract_file(data: bytes, filename: str, category: str | None = None) -> tuple[list[dict], list[str]]:
    """Dispatch to the correct reader based on the file extension."""
    category = category or guess_category(filename)
    lower = filename.lower()
    if lower.endswith(".pdf"):
        return extract_pdf(data, filename, category)
    if lower.endswith(".docx"):
        return extract_docx(data, filename, category)
    if lower.endswith(".txt") or lower.endswith(".md"):
        return extract_txt(data, filename, category)
    return [], [f"{filename}: unsupported file type. Please upload PDF, DOCX or TXT."]


def pasted_text_pages(text: str, label: str = "Pasted_Material.txt") -> list[dict]:
    """Manually pasted material is treated like an uploaded text document."""
    return _split_text(text, label, "Other")


def render_pdf_page(data: bytes, page_number: int, zoom: float = 1.4) -> bytes | None:
    """Render one PDF page as a PNG image (used by the evidence viewer)."""
    try:
        pdf = fitz.open(stream=data, filetype="pdf")
        page = pdf[page_number - 1]
        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom))
        png = pix.tobytes("png")
        pdf.close()
        return png
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Formatting pages for the AI prompt
# ---------------------------------------------------------------------------

def tag(page: dict) -> str:
    return f"[DOCUMENT: {page['doc']} | PDF PAGE: {page['page']}]"


def format_pages(pages: list[dict], per_page_limit: int | None = None) -> str:
    """Join pages into one block of text, each preceded by its source tag."""
    blocks = []
    for p in pages:
        text = p["text"]
        if per_page_limit and len(text) > per_page_limit:
            text = text[:per_page_limit] + "\n[... page text truncated for length ...]"
        blocks.append(f"{tag(p)} (Category: {p['category']})\n{text}")
    return "\n\n".join(blocks)


def total_chars(pages: list[dict]) -> int:
    return sum(len(p["text"]) for p in pages)


def document_index(pages: list[dict]) -> list[dict]:
    """One summary row per document: name, category, page count, readable pages."""
    index: dict[str, dict] = {}
    for p in pages:
        row = index.setdefault(p["doc"], {"Document": p["doc"], "Category": p["category"],
                                          "Pages": 0, "Readable pages": 0, "Characters": 0})
        row["Pages"] += 1
        if len(p["text"]) >= MIN_TEXT_CHARS:
            row["Readable pages"] += 1
        row["Characters"] += len(p["text"])
    return list(index.values())


# ---------------------------------------------------------------------------
# Simple keyword search (no vector database needed)
# ---------------------------------------------------------------------------

STOPWORDS = set("""a an the of to in on for and or but is are was were be been being this that these those
with by at from as it its into than then there their they them we our you your i my me he she his her
have has had do does did not no so such may might shall should will would can could kindly honourable
bench learned submit submitted submission sir madam please also which who whom what when where while
about above below under over very more most any all each other same before after upon herein thereof
mr mrs ms ld hon ble""".split())


def keywords(text: str) -> list[str]:
    words = re.findall(r"[A-Za-z][A-Za-z0-9()\-]{2,}|\d[\d,\.]*", text.lower())
    return [w.strip(".,") for w in words if w not in STOPWORDS]


def search_pages(pages: list[dict], query: str, top_k: int = 5) -> list[tuple[dict, int]]:
    """Score each page by how often the query words appear. Phrases score higher."""
    terms = keywords(query)
    if not terms:
        return []
    phrase = query.lower().strip()
    results = []
    for p in pages:
        low = p["text"].lower()
        score = sum(low.count(t) for t in set(terms))
        if len(phrase) > 4 and phrase in low:
            score += 10
        # numbers are strong signals in tax matters (amounts, dates)
        score += sum(3 for t in set(terms) if t[0].isdigit() and t in low)
        if score:
            results.append((p, score))
    results.sort(key=lambda x: -x[1])
    return results[:top_k]


def snippet(text: str, query: str, width: int = 220) -> str:
    """Return a short extract around the first matching keyword."""
    low = text.lower()
    for term in [query.lower()] + keywords(query):
        pos = low.find(term)
        if pos >= 0:
            start = max(0, pos - width // 2)
            return ("..." if start else "") + text[start:start + width].replace("\n", " ") + "..."
    return text[:width].replace("\n", " ") + "..."
