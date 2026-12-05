"""Check that every quoted source_clause really appears in the document.

The model is told to copy passages verbatim; this confirms it did. Each item
gets a `provenance_check` of:
  verified        found on the stated page
  page_corrected  found, but on another page; `page` is set to where it is
  not_found       not found anywhere; treat the item as unsupported
Matching ignores case, whitespace and typographic quote/dash differences.
"""

from __future__ import annotations

import re

_TRANSLATE = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-", " ": " "})


def normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text.translate(_TRANSLATE)).strip().lower()


def locate(passage: str, pages: list[str], stated_page: int | None) -> tuple[str, int | None]:
    """Return (status, page) for a passage. Pages are 1-based."""
    needle = normalise(passage)
    if not needle:
        return "not_found", stated_page
    norm = [normalise(p) for p in pages]

    def on_page(i: int) -> bool:
        return needle in norm[i]

    def starts_on_page(i: int) -> bool:
        # A passage may run over a page break: it starts on page i and is not wholly on page i + 1.
        return i + 1 < len(norm) and needle in f"{norm[i]} {norm[i + 1]}" and not on_page(i + 1)

    if stated_page is not None and 1 <= stated_page <= len(pages):
        i = stated_page - 1
        if on_page(i) or starts_on_page(i):
            return "verified", stated_page
    for i in range(len(pages)):
        if on_page(i):
            return "page_corrected", i + 1
    for i in range(len(pages)):
        if starts_on_page(i):
            return "page_corrected", i + 1
    return "not_found", stated_page


def check_extraction(data: dict, pages: list[str]) -> list[str]:
    """Annotate every sourced item in an extraction dict in place; return warnings."""
    warnings: list[str] = []

    def visit(node, path: str):
        if isinstance(node, dict):
            if "source_clause" in node and "page" in node:
                status, page = locate(node["source_clause"] or "", pages, node.get("page"))
                node["provenance_check"] = status
                if status == "page_corrected":
                    warnings.append(f"{path}: quoted text is on page {page}, not page {node['page']}; page corrected.")
                    node["page"] = page
                elif status == "not_found":
                    warnings.append(f"{path}: quoted source text was not found in the document; treat this item as unverified.")
            for k, v in node.items():
                if k != "source_clause":
                    visit(v, f"{path}.{k}" if path else k)
        elif isinstance(node, list):
            for i, v in enumerate(node):
                visit(v, f"{path}[{i}]")

    visit(data, "")
    return warnings


def check_changes(changes: list[dict], old_pages: list[str], new_pages: list[str]) -> list[str]:
    """Check old_/new_source_clause of each change against the right document."""
    warnings: list[str] = []
    for i, ch in enumerate(changes):
        for side, pages in (("old", old_pages), ("new", new_pages)):
            passage = ch.get(f"{side}_source_clause")
            if not passage:
                ch[f"{side}_provenance_check"] = None
                continue
            status, page = locate(passage, pages, ch.get(f"{side}_page"))
            ch[f"{side}_provenance_check"] = status
            if status == "page_corrected":
                warnings.append(f"changes[{i}] ({ch.get('field')}): {side} text is on page {page}, not {ch.get(f'{side}_page')}; page corrected.")
                ch[f"{side}_page"] = page
            elif status == "not_found":
                warnings.append(f"changes[{i}] ({ch.get('field')}): {side} source text was not found in the {side} document.")
    return warnings
