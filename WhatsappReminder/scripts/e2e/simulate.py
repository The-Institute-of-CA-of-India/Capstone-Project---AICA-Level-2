"""
Normal user ka poora din, screenshots ke saath: asli built extension, LIVE government portals,
aur WhatsApp ka fake page. Sirf test copy ke manifest mein portal permissions pehle se di jaati hain,
kyunki automation browser ka permission popup nahi daba sakta.

Chalane ke liye: npm run build, phir `python scripts/e2e/simulate.py`.
"""
import json, pathlib, shutil, sys, tempfile
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from run_e2e import DIST, FAKE_WA, PASS, ROOT, popup_sheet_confirm  # noqa: E402

OUT = ROOT / "docs" / "guide" / "simulation"


def run():
    OUT.mkdir(parents=True, exist_ok=True)
    ext = pathlib.Path(tempfile.mkdtemp(prefix="wcr-sim-ext-")) / "ext"
    shutil.copytree(DIST, ext)
    manifest = json.loads((ext / "manifest.json").read_text(encoding="utf-8"))
    # TEST COPY ONLY: asli build mein yeh permissions user "Allow" daba kar deta hai
    manifest["host_permissions"] += [f"https://www.{h}/*" for h in ("gst.gov.in", "incometax.gov.in", "rbi.org.in", "sebi.gov.in")]
    (ext / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            tempfile.mkdtemp(prefix="wcr-sim-"), headless=False,
            ignore_default_args=["--disable-extensions"],
            args=[f"--disable-extensions-except={ext}", f"--load-extension={ext}", "--no-first-run"],
        )
        ctx.route("https://web.whatsapp.com/**", lambda r: r.fulfill(status=200, content_type="text/html", body=FAKE_WA))
        sw = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event("serviceworker", timeout=20000)
        wa = ctx.new_page()
        wa.set_viewport_size({"width": 1100, "height": 650})
        wa.goto("https://web.whatsapp.com/")
        pop = ctx.new_page()
        pop.set_viewport_size({"width": 1360, "height": 860})
        pop.goto(f"chrome-extension://{sw.url.split('/')[2]}/popup.html?full=1")
        step = [0]

        def shot(name, page=None):
            step[0] += 1
            (page or pop).wait_for_timeout(500)
            (page or pop).screenshot(path=str(OUT / f"{step[0]:02d}-{name}.png"))
            print(f"step {step[0]}: {name}", flush=True)

        pop.wait_for_selector("#vault-view:not(.hidden)")
        shot("create-passphrase")
        pop.fill("#vault-pass", PASS); pop.fill("#vault-repeat", PASS); pop.click("#vault-submit")
        popup_sheet_confirm(pop, ack=True)
        pop.wait_for_selector("#main-view:not(.hidden)")

        pop.click("[data-tab=sets]")
        pop.fill("#set-name", "Asha"); pop.fill("#manual-members", "Asha"); pop.click("#save-set-btn")
        popup_sheet_confirm(pop)
        shot("recipient-set-saved")

        pop.click("[data-tab=find]")
        pop.select_option("#scan-ahead", "60"); pop.select_option("#scan-past", "30")
        shot("choose-duration-and-sources")
        pop.click("#scan-btn")
        pop.wait_for_selector("#found-panel:not(.hidden)", timeout=90000)
        pop.wait_for_timeout(1000)
        summary = pop.locator("#notice").inner_text()
        rows = pop.locator("#found-list .found")
        print("scan result:", summary)
        print("rows shown:", rows.count())
        shot("live-results")

        pop.click(".kind[data-kind=extended]")
        pop.wait_for_timeout(400)
        extended = pop.locator("#found-list .found").all_inner_texts()
        print("extended notices:", len(extended))
        for t in extended[:6]:
            print("   ", " ".join(t.split())[:230])
        shot("extended-only")

        pop.click(".kind[data-kind=all]")
        pop.fill("#found-search", "GSTR-1")
        pop.wait_for_timeout(300)
        boxes = pop.locator("#found-list .found input")
        for i in range(min(2, boxes.count())):
            pop.locator("#found-list .found input").nth(i).check()
        pop.select_option("#found-target", label="Asha")
        shot("tick-what-you-want")
        pop.click("#found-add")
        shot("confirm-add")
        popup_sheet_confirm(pop)
        pop.wait_for_timeout(1200)
        print("add result:", pop.locator("#notice").inner_text())

        pop.click("[data-tab=queue]")
        shot("reminders-waiting")
        card = pop.locator("#queue-list article.chat").first
        card.get_by_role("button", name="Test without sending").click()
        shot("test-confirm")
        popup_sheet_confirm(pop)
        pop.wait_for_timeout(2500)
        print("test:", pop.locator("#notice").inner_text(), "| messages on WhatsApp:", wa.evaluate("window.sent.length"))
        shot("test-passed")
        pop.locator("#queue-list article.chat").first.get_by_role("button", name="Review and send").click()
        shot("review-and-send")
        popup_sheet_confirm(pop, ack=True)
        pop.wait_for_timeout(9000)
        print("sent on fake WhatsApp:", wa.evaluate("JSON.stringify(window.sent)"))
        shot("status-sent")
        shot("whatsapp-received", wa)
        ctx.close()


if __name__ == "__main__":
    run()
