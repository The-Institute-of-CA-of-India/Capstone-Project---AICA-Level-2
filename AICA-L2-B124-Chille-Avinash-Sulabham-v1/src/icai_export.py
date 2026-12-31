"""Export only the approved batch from ICAI's visible results."""

import base64
import os
from pathlib import Path
import re
from time import monotonic, sleep
from urllib.parse import urlsplit
import winreg

from selenium.common.exceptions import ElementClickInterceptedException, StaleElementReferenceException
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait


RESULT_HOST = "udin.icai.org"
RESULT_PATH = "/ICAI/bulkVerifyList"
SINGLE_PATH = "/ICAI/document-details"
SINGLE_DETAILS = """(() => {
  const allowed = new Set(['UDIN', 'Status', 'Verification Date/Time', 'MRN/Name',
    'Document Type', 'Document Description', 'Particulars: Figures/Values']);
  return [...document.querySelectorAll('.document-details > .row > div:first-child > strong')].flatMap(label => {
    const value = label.parentElement.nextElementSibling;
    const name = label.innerText.trim().replace(/:$/, '');
    if (!allowed.has(name) || !value || !label.getClientRects().length || !value.getClientRects().length) return [];
    return [[name, value.innerText.trim()]];
  });
})()"""
PDF_NAMES = {"pdf", "download pdf", "export pdf", "download as pdf", "export to pdf", "export as pdf", "picture_as_pdf"}
PDF_ACTIONS = 'button, a, [role="button"], mat-icon[mattooltip], mat-icon[ng-reflect-message]'


def downloads_folder():
    key = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as folders:
            value, _ = winreg.QueryValueEx(folders, "{374DE290-123F-4565-9164-39C4925E467B}")
    except FileNotFoundError:
        return Path.home() / "Downloads"
    return Path(os.path.expandvars(value))


def on_results(driver, path, host=RESULT_HOST):
    url = urlsplit(driver.current_url)
    return (url.scheme, url.netloc, url.path, url.query, url.fragment) == ("https", host, path, "", "")


def normalized(value):
    return " ".join((value or "").casefold().split())


def export_control(driver, names=PDF_NAMES):
    matches = []
    for control in driver.find_elements(By.CSS_SELECTOR, PDF_ACTIONS):
        if not control.is_displayed() or not control.is_enabled():
            continue
        labels = [control.text, control.accessible_name]
        for element in [control, *control.find_elements(By.CSS_SELECTOR, "mat-icon, img, svg, svg title")]:
            labels.extend(element.get_dom_attribute(attr) for attr in (
                "title", "aria-label", "alt", "mattooltip", "ng-reflect-message", "data-mat-icon-name",
            ))
            labels.append(element.text)
            if element.tag_name == "title":
                labels.append(element.get_property("textContent"))
        if names.intersection(normalized(value) for value in labels):
            # Avoid counting a tooltip-bearing icon nested inside its export button twice.
            if control.tag_name == "mat-icon" and control.find_elements(
                By.XPATH, "./ancestor::*[self::button or self::a or @role='button']"
            ):
                continue
            matches.append(control)
    return matches[0] if len(matches) == 1 else None


def matched_rows(driver, udins):
    for table in driver.find_elements(By.CSS_SELECTOR, "table, mat-table, [role=table]"):
        headers = table.find_elements(By.CSS_SELECTOR, "th, mat-header-cell, [role=columnheader]")
        indices = [index for index, cell in enumerate(headers) if normalized(cell.text) in {"udin", "udin number"}]
        if len(indices) != 1:
            continue
        column = indices[0]
        rows = []
        for row in table.find_elements(By.CSS_SELECTOR, "tr, mat-row, [role=row]"):
            cells = row.find_elements(By.CSS_SELECTOR, "td, mat-cell, [role=cell]")
            if len(cells) > column and row.is_displayed():
                rows.append((cells[column].text.strip().upper(), row))
        shown = [udin for udin, _ in rows]
        # Export a partial list only when ICAI explicitly shows how many results it returned.
        totals = re.findall(r"\bTotal\s+Rows\s*:\s*(\d+)\b", driver.find_element(By.TAG_NAME, "body").text, re.I)
        complete = len(shown) == len(udins) or totals == [str(len(shown))]
        if shown and complete and len(set(shown)) == len(shown) and set(shown).issubset(udins):
            return rows
    return None


def click_visible(driver, element):
    driver.execute_script('arguments[0].scrollIntoView({block:"center"});', element)
    try:
        element.click()
    except ElementClickInterceptedException:
        # ICAI's scrollable list can cover a result control during a viewport click.
        if not element.is_displayed() or not element.is_enabled():
            raise
        driver.execute_script("arguments[0].click();", element)


def select_results(driver, rows):
    for row in rows:
        inputs = row.find_elements(By.CSS_SELECTOR, 'input[type="checkbox"]')
        if len(inputs) != 1 or not inputs[0].is_enabled():
            raise ValueError("Expected one enabled selection checkbox per result")
        checkbox = inputs[0]
        if checkbox.is_selected():
            continue
        labels = row.find_elements(By.CSS_SELECTOR, "label[for]")
        checkbox_id = checkbox.get_dom_attribute("id")
        target = next((label for label in labels if label.is_displayed() and label.get_dom_attribute("for") == checkbox_id), checkbox)
        click_visible(driver, target)
        if not checkbox.is_selected():
            raise ValueError("Could not confirm the result row selection")


def report_downloaded(destination):
    for report in destination.glob("*.pdf"):
        with report.open("rb") as source:
            if source.read(5) == b"%PDF-":
                return report
    return None


def download_preview(driver, original, previous, origin, path, host):
    if not on_results(driver, path, host):
        return False
    targets = driver.execute_cdp_cmd("Target.getTargets", {})["targetInfos"]
    previews = [
        target["url"] for target in targets
        if target["targetId"] not in previous and target.get("openerId") == original
        and target["type"] == "page" and target["url"].startswith(f"blob:{origin}/")
    ]
    if len(previews) != 1:
        return False
    driver.execute_script(
        """const link = document.createElement('a');
           link.href = arguments[0]; link.download = 'ICAI-UDIN-results.pdf';
           document.body.append(link); link.click(); link.remove();""",
        previews[0],
    )
    return True


def export_bulk_report(driver, udins, destination, *, host=RESULT_HOST):
    def controls(_):
        if not on_results(driver, RESULT_PATH, host):
            raise ValueError("Left the ICAI bulk result page")
        rows = matched_rows(driver, udins)
        export = export_control(driver) if rows else None
        return (rows, export) if export else None

    rows, _ = WebDriverWait(driver, 10, ignored_exceptions=(StaleElementReferenceException,)).until(controls)
    returned = [udin for udin, _ in rows]
    select_results(driver, [row for _, row in rows])
    current, export = controls(None) or (None, None)
    if export is None or returned != [udin for udin, _ in current]:
        raise ValueError("The PDF export control changed")
    return export_report(driver, export, destination, RESULT_PATH, host), returned


def export_single_report(driver, udin, destination, *, host=RESULT_HOST):
    def details(_):
        if not on_results(driver, SINGLE_PATH, host):
            raise ValueError("Left the ICAI single result page")
        fields = driver.execute_script("return " + SINGLE_DETAILS)
        report = single_result_text(fields, udin)
        return report or None

    report = WebDriverWait(driver, 10, ignored_exceptions=(StaleElementReferenceException,)).until(details)
    if not on_results(driver, SINGLE_PATH, host):
        raise ValueError("Left the ICAI single result page")
    printout = driver.execute_cdp_cmd("Page.printToPDF", {"printBackground": True})["data"]
    save_single_pdf(destination, printout)
    return report


def single_result_text(fields, udin):
    details = dict(fields)
    if len(details) != len(fields) or details.get("UDIN", "").upper() != udin:
        return None
    if not details.get("Status") or not details.get("Verification Date/Time"):
        return None
    # Put all fields in the same labeled format as the official bulk PDF.
    ordered = ("UDIN", "MRN/Name", "Document Type", "Document Description", "Particulars: Figures/Values", "Status")
    return "\n".join(f"{label}: {details[label]}" for label in ordered if details.get(label))


def save_single_pdf(destination, printout):
    data = base64.b64decode(printout, validate=True)
    if not data.startswith(b"%PDF-") or len(data) > 10 * 1024 * 1024:
        raise ValueError("Unsupported ICAI result printout")
    with (destination / "ICAI-UDIN-result.pdf").open("xb") as file:
        file.write(data)


def export_report(driver, export, destination, path, host):
    original = driver.execute_cdp_cmd("Target.getTargetInfo", {})["targetInfo"]["targetId"]
    targets = {target["targetId"] for target in driver.execute_cdp_cmd("Target.getTargets", {})["targetInfos"]}
    page = urlsplit(driver.current_url)
    origin = f"{page.scheme}://{page.netloc}"
    click_visible(driver, export)
    deadline = monotonic() + 30
    preview_requested = False
    while monotonic() < deadline:
        report = report_downloaded(destination)
        if report:
            return report
        if not preview_requested:
            preview_requested = download_preview(driver, original, targets, origin, path, host)
        sleep(0.5)
    return None
