#!/usr/bin/env python3
"""Download official CBDT notifications, circulars and press release PDFs."""

from __future__ import annotations

import argparse
import asyncio
import csv
import re
import sys
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlparse

from playwright.async_api import async_playwright


OFFICIAL_HOST = "www.incometaxindia.gov.in"
SOURCES = [
    {
        "kind": "notification",
        "name": "notifications",
        "url": "https://www.incometaxindia.gov.in/en/notifications",
        "card_selector": "div.card-body:has(button[aria-label^='Print Notification'])",
        "title_selector": "button.card-title",
        "date_selector": ".published-text + span",
        "button_selector": "button[aria-label^='Print Notification']",
        "download_mode": "print",
    },
    {
        "kind": "circular, instruction or order",
        "name": "circulars",
        "url": "https://www.incometaxindia.gov.in/circulars",
        "card_selector": "div.card-body:has(button[aria-label^='Print Circular'])",
        "title_selector": "button.card-title",
        "date_selector": ".published-text + span",
        "button_selector": "button[aria-label^='Print Circular']",
        "download_mode": "print",
    },
    {
        "kind": "press release",
        "name": "press_releases",
        "url": "https://www.incometaxindia.gov.in/press-release",
        "card_selector": "div.etds-misc-cards:has(button[aria-label^='Download PDF for'])",
        "title_selector": ".card-title-texts",
        "date_selector": ".date-in-card",
        "button_selector": "button[aria-label^='Download PDF for']",
        "download_mode": "download",
    },
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from-date", default="2026-04-01", help="Start date, YYYY-MM-DD (inclusive)")
    parser.add_argument("--to-date", default="2026-12-04", help="End date, YYYY-MM-DD (inclusive)")
    parser.add_argument("--output", type=Path, default=Path("IncomeTaxNotifications"), help="Output folder")
    parser.add_argument("--headed", action="store_true", help="Show the browser while collecting documents")
    return parser.parse_args()


def parse_date(value: str) -> date:
    return datetime.strptime(value, "%Y-%m-%d").date()


def parse_published_date(text: str) -> date | None:
    match = re.search(r"([A-Za-z]+\s+\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4})", text, re.I)
    if not match:
        return None
    normalized = re.sub(r"(?<=\d)(st|nd|rd|th)", "", match.group(1), flags=re.I).replace(",", "")
    for fmt in ("%B %d %Y", "%b %d %Y"):
        try:
            return datetime.strptime(normalized, fmt).date()
        except ValueError:
            pass
    return None


def classify_circular_title(title: str) -> str:
    if re.search(r"\binstructions?\b", title, re.I):
        return "instruction"
    if re.search(r"\borders?\b", title, re.I):
        return "order"
    return "circular"


def safe_filename(title: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", title).strip("._")
    cleaned = re.sub(r"_+", "_", cleaned)[:150]
    if not cleaned or cleaned.upper() in {"CON", "PRN", "AUX", "NUL"}:
        cleaned = "Income_Tax_Update"
    return cleaned + ".pdf"


async def fetch_print_pdf(page, context, button, target: Path) -> str:
    async with page.expect_popup(timeout=15000) as popup_info:
        await button.click()
    popup = await popup_info.value
    try:
        await popup.wait_for_load_state("domcontentloaded", timeout=20000)
        pdf_url = popup.url
        if urlparse(pdf_url).hostname != OFFICIAL_HOST:
            raise RuntimeError(f"Unexpected document address: {pdf_url}")
        response = await context.request.get(pdf_url, timeout=30000)
        if not response.ok:
            raise RuntimeError(f"PDF request returned HTTP {response.status}")
        content = await response.body()
        if not content.startswith(b"%PDF-"):
            raise RuntimeError("The official document link did not return a PDF file.")
        target.write_bytes(content)
        return pdf_url
    finally:
        await popup.close()


async def fetch_press_release_pdf(page, button, target: Path) -> str:
    async with page.expect_download(timeout=20000) as download_info:
        await button.click()
    download = await download_info.value
    await download.save_as(target)
    if target.read_bytes()[:5] != b"%PDF-":
        target.unlink(missing_ok=True)
        raise RuntimeError("The press release download was not a PDF file.")
    return download.url


def record_type(source_name: str, title: str) -> str:
    if source_name == "circulars":
        return classify_circular_title(title)
    return "notification" if source_name == "notifications" else "press release"


async def collect_source(browser, source, start: date, end: date, output: Path, manifest_rows: list[dict[str, str]]) -> tuple[int, int]:
    context = await browser.new_context(accept_downloads=True)
    page = await context.new_page()
    page.set_default_timeout(15000)
    await page.goto(source["url"], wait_until="domcontentloaded")
    await page.locator(source["button_selector"]).first.wait_for(state="visible", timeout=60000)

    # Keep notification PDFs at the original tool's output path so a prior
    # notification-only run can be reused without moving or overwriting files.
    output_dir = output if source["name"] == "notifications" else output / source["name"]
    output_dir.mkdir(parents=True, exist_ok=True)
    source_count = 0
    failure_count = 0
    page_number = 1
    seen_titles: set[str] = set()

    while True:
        cards = page.locator(source["card_selector"])
        count = await cards.count()
        if not count:
            raise RuntimeError(f"The {source['name']} list became empty on page {page_number}.")

        dates_on_page: list[date] = []
        for index in range(count):
            card = cards.nth(index)
            title = (await card.locator(source["title_selector"]).inner_text()).strip()
            date_text = (await card.locator(source["date_selector"]).inner_text()).strip()
            issue_date = parse_published_date(date_text)
            item_type = record_type(source["name"], title)
            if not issue_date:
                manifest_rows.append({"type": item_type, "source": source["name"], "date": "", "title": title, "pdf_url": "", "file": "", "status": "Could not read publication date"})
                print(f"{source['name']} page {page_number}: could not read date: {title}")
                continue

            dates_on_page.append(issue_date)
            if issue_date < start or issue_date > end:
                continue

            source_count += 1
            print(f"[{source['name']} {source_count}] {issue_date.isoformat()} — {title}")
            if title in seen_titles:
                manifest_rows.append({"type": item_type, "source": source["name"], "date": issue_date.isoformat(), "title": title, "pdf_url": "", "file": "", "status": "Duplicate listing skipped"})
                continue
            seen_titles.add(title)

            filename = safe_filename(title)
            target = output_dir / filename
            if target.exists() and target.stat().st_size:
                manifest_rows.append({"type": item_type, "source": source["name"], "date": issue_date.isoformat(), "title": title, "pdf_url": "", "file": str(target.relative_to(output)), "status": "Already present"})
                continue

            pdf_url = ""
            status = "Downloaded"
            try:
                button = card.locator(source["button_selector"])
                if source["download_mode"] == "print":
                    pdf_url = await fetch_print_pdf(page, context, button, target)
                else:
                    pdf_url = await fetch_press_release_pdf(page, button, target)
                manifest_rows.append({"type": item_type, "source": source["name"], "date": issue_date.isoformat(), "title": title, "pdf_url": pdf_url, "file": str(target.relative_to(output)), "status": status})
            except Exception as exc:
                failure_count += 1
                status = f"Download failed: {exc}"
                print(f"  {status}", file=sys.stderr)
                manifest_rows.append({"type": item_type, "source": source["name"], "date": issue_date.isoformat(), "title": title, "pdf_url": pdf_url, "file": "", "status": status})

        # Each official listing is newest-first. Stop after a complete page
        # falls before the requested start date.
        if dates_on_page and max(dates_on_page) < start:
            break
        next_button = page.locator("#pagination-next-button")
        if await next_button.count() == 0 or not await next_button.is_enabled():
            break
        previous_page = await page.locator("#pagination-input-box").input_value()
        await next_button.click()
        await page.wait_for_function(
            "previous => document.querySelector('#pagination-input-box')?.value !== previous",
            arg=previous_page,
            timeout=20000,
        )
        await page.locator(source["button_selector"]).first.wait_for(state="visible")
        page_number += 1

    await context.close()
    return source_count, failure_count


async def main() -> int:
    args = parse_args()
    start, end = parse_date(args.from_date), parse_date(args.to_date)
    if start > end:
        raise SystemExit("Start date must be on or before end date.")
    args.output.mkdir(parents=True, exist_ok=True)

    rows: list[dict[str, str]] = []
    matched = 0
    failures = 0
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=not args.headed)
        for source in SOURCES:
            print(f"\nCollecting {source['name']} from {source['url']}")
            try:
                count, failed = await collect_source(browser, source, start, end, args.output, rows)
                matched += count
                failures += failed
            except Exception as exc:
                failures += 1
                print(f"Could not collect {source['name']}: {exc}", file=sys.stderr)
                rows.append({"type": source["kind"], "source": source["name"], "date": "", "title": "Source collection", "pdf_url": "", "file": "", "status": f"Source failed: {exc}"})
        await browser.close()

    manifest = args.output / "manifest.csv"
    with manifest.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=["type", "source", "date", "title", "pdf_url", "file", "status"])
        writer.writeheader()
        writer.writerows(rows)

    downloaded = sum(row["status"] == "Downloaded" for row in rows)
    print(f"\nFinished: {downloaded} PDFs downloaded; {failures} failures across {matched} matching listings.")
    print(f"Folder: {args.output.resolve()}")
    print(f"Manifest: {manifest.resolve()}")
    return 0 if failures == 0 else 2


if __name__ == "__main__":
    try:
        raise SystemExit(asyncio.run(main()))
    except KeyboardInterrupt:
        print("Stopped by user.", file=sys.stderr)
        raise SystemExit(130)
