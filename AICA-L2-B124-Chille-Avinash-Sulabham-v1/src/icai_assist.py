"""Fill the ICAI verification form in a visible, disposable Edge session."""

import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory, mkdtemp
from time import monotonic, sleep
from urllib.parse import urlsplit
from zipfile import ZIP_DEFLATED, ZipFile

from selenium import webdriver
from selenium.common.exceptions import (
    InvalidSessionIdException,
    NoSuchWindowException,
    StaleElementReferenceException,
    WebDriverException,
)
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.edge.service import Service
from selenium.webdriver.support.ui import WebDriverWait

from icai_export import RESULT_PATH, SINGLE_PATH, downloads_folder, export_bulk_report, export_single_report, on_results
from icai_report import extract_report


FORM = "https://udin.icai.org/ICAI/verifyUDIN"
ROOT = Path(__file__).resolve().parent.parent


class VerificationForm:
    def __init__(self, driver, url=FORM):
        self.driver = driver
        self.location = urlsplit(url)
        self.wait = WebDriverWait(driver, 12, ignored_exceptions=(StaleElementReferenceException,))

    def check_location(self):
        actual = urlsplit(self.driver.current_url)
        if (actual.scheme, actual.netloc, actual.path) != (
            self.location.scheme, self.location.netloc, self.location.path
        ):
            raise ValueError("Unexpected verification page")
        if actual.query or actual.fragment:
            raise ValueError("Unexpected verification page")

    def elements(self, selector):
        self.check_location()
        return self.driver.find_elements(By.CSS_SELECTOR, selector)

    def one(self, selector, *, label=None, visible=True):
        def find(_):
            matches = [
                element for element in self.elements(selector)
                if (not visible or element.is_displayed())
                and (label is None or element.text.strip() == label)
            ]
            return matches[0] if len(matches) == 1 and matches[0].is_enabled() else None

        return self.wait.until(find)

    def click(self, element):
        self.check_location()
        self.driver.execute_script('arguments[0].scrollIntoView({block:"center"});', element)
        element.click()

    def select_country(self):
        selected = self.one('ng-select:has(input#number) .ng-value-label')
        if selected.text.strip() != "+91":
            self.click(self.one("input#number"))
            self.click(self.one('[role="option"]', label="+91"))
            self.one('ng-select:has(input#number) .ng-value-label', label="+91")

    def fill_text(self, element, value):
        self.click(element)
        element.send_keys(Keys.CONTROL, "a")
        element.send_keys(value, Keys.TAB)
        if element.get_property("value") != value:
            raise ValueError("A verification field did not retain its value")

    def fill(self, batch, workbook):
        self.click(self.one("input#verifier"))
        self.click(self.one('[role="option"]', label="Others"))
        self.one('ng-select:has(input#verifier) .ng-value-label', label="Others")
        self.select_country()
        for field in ("name", "number", "email"):
            key = "mobile" if field == "number" else field
            self.fill_text(self.one(f'input[formcontrolname="{field}"]'), batch[key])

        udins = batch["udins"]
        label = self.one("label[for]", label="Bulk Verify" if workbook else "Single Verify")
        radio_id = label.get_dom_attribute("for")
        self.click(label)
        radio = self.one(f'input[type="radio"][id="{radio_id}"]', visible=False)
        self.wait.until(lambda _: radio.is_selected())
        if workbook:
            self.click(self.one("button", label="Upload File"))
            self.one('[role="dialog"] input[type="file"]', visible=False).send_keys(str(workbook))
            self.wait.until(lambda _: self.udin_values() == udins)
        else:
            self.fill_text(self.one(UDIN_INPUT), udins[0])

    def udin_values(self):
        return [
            element.get_property("value") for element in self.elements(UDIN_INPUT)
            if element.is_displayed() and element.get_property("value")
        ]


UDIN_INPUT = 'input[formcontrolname="udinNo"]'
VERIFY_BUTTONS = "button.mat-raised-button:not(.verify-udin-btn)"
DIALOGS = '[role="dialog"], [role="alertdialog"], .swal2-popup, mat-dialog-container'


class FinalVerification:
    def __init__(self, form, expected_udins):
        self.form = form
        self.udins = sorted(expected_udins)
        self.saw_otp_request = False
        self.submitted_at = None
        self.acknowledged_at = None
        self.done = False

    def buttons(self, label):
        return [element for element in self.form.elements(VERIFY_BUTTONS)
                if element.is_displayed() and element.text.strip() == label]

    def dialogs(self):
        visible = [dialog for dialog in self.form.elements(DIALOGS) if dialog.is_displayed()]
        # Angular can place a dialog with a role inside its dialog container.
        return [dialog for dialog in visible
                if not any(child in visible for child in dialog.find_elements(By.CSS_SELECTOR, DIALOGS))]

    def success_button(self, dialogs):
        if len(dialogs) != 1:
            return None
        dialog = dialogs[0]
        lines = [" ".join(line.casefold().split()) for line in dialog.text.splitlines()]
        single = len(self.udins) == 1 and any(
            line in {"udin verified successfully", "udin has been verified successfully"} for line in lines
        )
        counts = [re.fullmatch(r"(\d{1,2})\s*:\s*udins? verified successfully", line) for line in lines]
        bulk = any(match and 1 <= int(match[1]) <= len(self.udins) for match in counts)
        if "success" not in lines or not (single or bulk):
            return None
        buttons = [
            button for button in dialog.find_elements(By.CSS_SELECTOR, 'button, [role="button"]')
            if button.is_displayed() and button.is_enabled() and button.text.strip().casefold() == "ok"
        ]
        return buttons[0] if len(buttons) == 1 else None

    def check(self):
        if self.done:
            if self.acknowledged_at is not None and monotonic() - self.acknowledged_at >= 45:
                self.acknowledged_at = None
                return "submission-review"
            return None
        try:
            self.form.check_location()
        except ValueError:
            return None
        dialogs = self.dialogs()
        if dialogs and (self.submitted_at is not None or sorted(self.form.udin_values()) == self.udins):
            success = self.success_button(dialogs)
            if success is not None:
                self.done = True
                self.form.click(success)
                self.acknowledged_at = monotonic()
                return "opening-results"
        if self.submitted_at is not None:
            prompt = any(dialog.find_elements(By.CSS_SELECTOR, 'button, [role="button"]') for dialog in dialogs)
            if prompt or monotonic() - self.submitted_at >= 45:
                self.done = True
                return "submission-review"
            return None
        otp_buttons = self.buttons("Send OTP")
        if len(otp_buttons) == 1:
            self.saw_otp_request = True
        if dialogs or not self.saw_otp_request or any(button.is_enabled() for button in otp_buttons):
            return None
        # ICAI enables this final control after both human OTP checks succeed.
        verify = [button for button in self.buttons("Verify UDIN") if button.is_enabled()]
        if len(verify) != 1:
            return None
        if sorted(self.form.udin_values()) != self.udins:
            self.done = True
            return "submission-review"
        self.submitted_at = monotonic()
        self.form.click(verify[0])
        return "submitting"


def create_bulk_workbook(directory, udins):
    if not 2 <= len(udins) <= 10 or not all(re.fullmatch(r"[0-9]{8}[A-Z]{6}[0-9]{4}", udin) for udin in udins):
        raise ValueError("Invalid bulk UDIN list")
    workbook = directory / "ICAI-UDIN-batch.xlsx"
    sheet = "xl/worksheets/sheet1.xml"
    with ZipFile(ROOT / "assets" / "icai-bulk-template.xlsx") as template:
        contents = template.read(sheet).decode("utf-8")
        # These are the editable UDIN cells in ICAI's worksheet.
        for row, udin in enumerate(udins, start=2):
            contents, count = re.subn(
                rf'<c r="A{row}" s="([0-9]+)"/>',
                lambda match: f'<c r="A{row}" s="{match[1]}" t="inlineStr"><is><t>{udin}</t></is></c>',
                contents,
            )
            if count != 1:
                raise ValueError("The ICAI workbook layout has changed")
        with ZipFile(workbook, "w", ZIP_DEFLATED) as output:
            for item in template.namelist():
                output.writestr(item, contents if item == sheet else template.read(item))
    return workbook


def open_edge(directory, *, download_to=None, headless=False):
    options = webdriver.EdgeOptions()
    options.add_argument("--no-first-run")
    options.add_argument("--inprivate")
    options.add_argument("--window-size=1400,1000")
    options.add_argument(f"--user-data-dir={directory / 'edge'}")
    prefs = {"download.prompt_for_download": False}
    if download_to is not None:
        prefs["download.default_directory"] = str(download_to)
    options.add_experimental_option("prefs", prefs)
    if headless:
        options.add_argument("--headless=new")
    return webdriver.Edge(service=Service(str(ROOT / "runtime" / "msedgedriver.exe")), options=options)


def run(directory, batch, download_to):
    workbook = create_bulk_workbook(directory, batch["udins"]) if len(batch["udins"]) > 1 else None
    with open_edge(directory, download_to=download_to) as driver:
        driver.set_page_load_timeout(35)
        form = VerificationForm(driver)
        final = FinalVerification(form, batch["udins"])
        try:
            driver.get(FORM)
            form.fill(batch, workbook)
            print("ready")
        except (ValueError, WebDriverException):
            print("manual")
            final.done = True

        result_path = RESULT_PATH if workbook else SINGLE_PATH
        pending_export = True
        try:
            while driver.window_handles:
                if pending_export and not on_results(driver, result_path):
                    try:
                        stage = final.check()
                        if stage:
                            print(stage)
                    except StaleElementReferenceException:
                        # Before clicking, a rerender can settle on the next poll.
                        if final.submitted_at is not None or final.done:
                            final.done = True
                            print("submission-review")
                    except (ValueError, WebDriverException):
                        final.done = True
                        print("submission-review")
                if pending_export and on_results(driver, result_path):
                    pending_export = False
                    print("exporting")
                    try:
                        returned = None
                        if workbook:
                            report, returned = export_bulk_report(driver, batch["udins"], download_to)
                            if report is None:
                                print("export-manual")
                                continue
                            print("downloaded")
                            try:
                                result_text = extract_report(report)
                            except Exception:
                                print("review-required")
                                continue
                        else:
                            result_text = export_single_report(driver, batch["udins"][0], download_to)
                            print("downloaded")
                        print(json.dumps({"report": result_text, **({"returnedUdins": returned} if returned is not None else {})}))
                        if sys.stdin.buffer.readline().strip() == b"advance":
                            return
                    except (OSError, ValueError, WebDriverException):
                        print("export-manual")
                sleep(2)
        except (InvalidSessionIdException, NoSuchWindowException):
            pass


def main():
    download_to = None
    try:
        batch = json.loads(sys.stdin.buffer.readline())
        reports = downloads_folder() / "ICAI UDIN Reports"
        reports.mkdir(parents=True, exist_ok=True)
        download_to = Path(mkdtemp(dir=reports, prefix="Batch-"))
        with TemporaryDirectory(prefix="private-udin-", ignore_cleanup_errors=True) as path:
            run(Path(path), batch, download_to)
    except Exception:
        print("failed")
        return 1
    finally:
        if download_to is not None:
            try:
                download_to.rmdir()
            except OSError:
                pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
