"""
End-to-end test: asli built extension (dist/chrome) Chrome mein load hota hai, popup khulta hai,
aur web.whatsapp.com ka FAKE page route hota hai (asli WhatsApp ka DOM nahi, sirf structure).
Content script usi fake page par chalti hai, jaise asli page par.

Chalane ke liye: npm run build, phir `python scripts/e2e/run_e2e.py`.
Passphrase, key aur chat ke naam test-only hain. Kuch bhi asli WhatsApp par nahi jaata.
"""
import datetime, json, os, pathlib, sys, tempfile, time
from playwright.sync_api import sync_playwright, expect

ROOT = pathlib.Path(__file__).resolve().parents[2]
DIST = ROOT / "dist" / "chrome"
PASS = "e2e-passphrase-123"
AI_KEY = os.environ.get("E2E_AI_KEY", "")  # sirf env se; file mein nahi
DUE = (datetime.date.today() + datetime.timedelta(days=3))
NOTICE = f"TDS deposit is due on {DUE:%d/%m/%Y}"

FAKE_WA = """<!doctype html><meta charset="utf-8"><title>WhatsApp (fake)</title>
<style>body{font-family:sans-serif;margin:0;display:flex;height:100vh}
#pane-side{width:280px;background:#111;color:#eee;overflow:auto}
#main{flex:1;display:flex;flex-direction:column;background:#0b141a;color:#eee}
header{padding:12px;border-bottom:1px solid #222}footer{padding:10px;display:flex;gap:8px}
[contenteditable]{flex:1;min-height:20px;padding:8px;background:#222;border-radius:6px}
.row{padding:12px;border-bottom:1px solid #222;cursor:pointer}
</style>
<div id="side">
  <div id="side-search"><input data-tab="3" type="text" aria-label="Search" style="width:90%;margin:8px"></div>
  <div id="pane-side"><div id="rows"></div></div>
</div>
<div id="main">
  <header><span data-testid="conversation-info-header-chat-title" dir="auto" id="title"></span>
    <div data-testid="chat-subtitle"><span id="sub"></span></div></header>
  <div id="log" style="flex:1;padding:12px;overflow:auto"></div>
  <footer><div contenteditable="true" data-tab="10" role="textbox" id="composer"></div>
    <button data-testid="send" id="send" aria-label="Send">Send</button></footer>
</div>
<script>
window.sent = [];
const chats = [["Asha", "last: ok thanks"], ["Ravi Shah", "last: see you"]];
const rows = document.getElementById("rows");
function addRow(name, preview) {
  const r = document.createElement("div");
  r.setAttribute("data-testid", "cell-frame-container");
  r.setAttribute("role", "listitem");
  r.className = "row";
  // Asli probe jaisa: pehle ek span[title] (icon jaisa), naam cell-frame-title mein
  const icon = document.createElement("span"); icon.setAttribute("title", "default-group"); r.append(icon);
  const t = document.createElement("div"); t.setAttribute("data-testid", "cell-frame-title");
  const s = document.createElement("span"); s.textContent = name; t.append(s);
  const p = document.createElement("div"); p.textContent = preview;
  r.append(t, p);
  r.addEventListener("mousedown", () => { title.textContent = name; sub.textContent = preview; });
  rows.append(r);
}
const title = document.getElementById("title"), sub = document.getElementById("sub");
const composer = document.getElementById("composer");
chats.forEach(([n, p]) => addRow(n, p));
document.getElementById("send").addEventListener("click", () => {
  if (!title.textContent) return;
  window.sent.push({ chat: title.textContent, text: composer.textContent });
  const m = document.createElement("div"); m.textContent = `→ ${title.textContent}: ${composer.textContent}`;
  document.getElementById("log").append(m);
  composer.textContent = "";
});
window.addRowForTest = addRow;
window.clearRows = () => rows.replaceChildren();
</script>"""


def popup_sheet_confirm(page, ack=False):
    page.wait_for_selector("dialog.sheet[open]", timeout=8000)
    if ack:
        page.locator("dialog.sheet input[type=checkbox]").first.check()
    page.locator("dialog.sheet .btn.go, dialog.sheet .btn.danger").last.click()
    page.wait_for_selector("dialog.sheet[open]", state="detached", timeout=8000)


def card_text(page):
    return page.locator("#queue-list article.chat").first.inner_text().replace(chr(10), " / ")


def notice_text(page):
    return page.locator("#notice").inner_text()


def run():
    results = []

    def check(name, ok, info=""):
        results.append((ok, name, info))
        print(("PASS " if ok else "FAIL ") + name + (f"  [{info}]" if info else ""), flush=True)

    profile = tempfile.mkdtemp(prefix="wcr-e2e-")
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            profile,
            headless=False,
            ignore_default_args=["--disable-extensions"],
            args=[f"--disable-extensions-except={DIST}", f"--load-extension={DIST}", "--no-first-run"],
        )
        ctx.route("https://web.whatsapp.com/**", lambda route: route.fulfill(status=200, content_type="text/html", body=FAKE_WA))
        # Extension ka background worker
        sw = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event("serviceworker", timeout=20000)
        ext_id = sw.url.split("/")[2]
        wa = ctx.new_page()
        wa.goto("https://web.whatsapp.com/")
        wa.wait_for_selector("#rows")
        pop = ctx.new_page()
        pop.set_viewport_size({"width": 420, "height": 640})
        pop.goto(f"chrome-extension://{ext_id}/popup.html")
        pop.wait_for_selector("#vault-view:not(.hidden)", timeout=10000)

        # 1. Vault banana
        pop.fill("#vault-pass", PASS)
        pop.fill("#vault-repeat", PASS)
        pop.click("#vault-submit")
        popup_sheet_confirm(pop, ack=True)
        pop.wait_for_selector("#main-view:not(.hidden)", timeout=10000)
        check("vault created and unlocked", True)

        # 2. Recipient set
        pop.click("[data-tab=sets]")
        pop.fill("#set-name", "Asha")
        pop.fill("#manual-members", "Asha")
        pop.click("#save-set-btn")
        popup_sheet_confirm(pop)
        pop.wait_for_timeout(600)
        check("recipient set saved", pop.locator("#sets-list .chat").count() >= 1)

        # 3. Rule
        pop.click("[data-tab=rules]")
        pop.select_option("#rule-category", "CUSTOM")
        pop.select_option("#rule-set", label="Asha (1)")
        pop.click("#save-rule-btn")
        popup_sheet_confirm(pop)
        pop.wait_for_timeout(600)
        check("rule saved", pop.locator("#rules-list .chat").count() >= 1)

        # 4. Notice se reminder
        pop.click("[data-tab=queue]")
        pop.fill("#manual-deadline", NOTICE)
        pop.click("#analyze-btn")
        popup_sheet_confirm(pop)
        pop.wait_for_timeout(800)
        card = pop.locator("#queue-list article.chat").first
        check("notice became a waiting reminder", card.count() > 0 and "Waiting" in card.inner_text(), notice_text(pop)[:80])

        # 5. Test without sending: fake page par kuch nahi bhejna
        card.get_by_role("button", name="Test without sending").click()
        popup_sheet_confirm(pop)
        pop.wait_for_timeout(2500)
        check("test passes and sends nothing", "Test passed" in notice_text(pop) and wa.evaluate("window.sent.length") == 0, notice_text(pop)[:80] + " || card: " + pop.locator("#queue-list article.chat").first.inner_text()[-160:].replace(chr(10), " / "))

        # 6. Review and send
        card = pop.locator("#queue-list article.chat").first
        card.get_by_role("button", name="Review and send").click()
        popup_sheet_confirm(pop, ack=True)
        pop.wait_for_timeout(9000)
        sent = wa.evaluate("window.sent")
        check("approved reminder reaches the right chat", len(sent) == 1 and sent[0]["chat"] == "Asha" and "TDS" in sent[0]["text"], json.dumps(sent)[:140])
        check("queue shows Sent", pop.locator("#queue-list .state.sent").count() >= 1)

        # 7. Draft safety: user ne composer mein kuch likha
        wa.fill("#composer", "") if False else wa.evaluate("document.getElementById('composer').textContent='my draft'")
        wa.evaluate("document.getElementById('composer').dispatchEvent(new Event('input'))")
        pop.click("[data-tab=queue]")
        pop.fill("#manual-deadline", f"TDS payment is due on {(DUE + datetime.timedelta(days=1)):%d/%m/%Y}")
        pop.click("#analyze-btn")
        popup_sheet_confirm(pop)
        pop.wait_for_timeout(800)
        pending = pop.locator("#queue-list article.chat").filter(has_text="Waiting").first
        pending.get_by_role("button", name="Test without sending").click()
        popup_sheet_confirm(pop)
        pop.wait_for_timeout(2500)
        check("draft is never touched", wa.evaluate("document.getElementById('composer').textContent") == "my draft" and "already has text" in card_text(pop), card_text(pop)[-140:])
        wa.evaluate("document.getElementById('composer').textContent=''")

        # 8. Duplicate naam: do chats ek hi naam se
        wa.evaluate("window.addRowForTest('Asha', 'second chat')")
        pop.wait_for_timeout(300)
        pop.locator("#queue-list article.chat").filter(has_text="Waiting").first.get_by_role("button", name="Test without sending").click()
        popup_sheet_confirm(pop)
        pop.wait_for_timeout(2500)
        check("duplicate chat names stop the send with a clear message", "more than one chat" in card_text(pop).lower(), card_text(pop)[-160:])

        # AI wale steps ko asli key chahiye; key na ho toh saaf SKIP, pass nahi gina jaata
        if not AI_KEY:
            print("SKIP AI model list, ping and rewrite (set E2E_AI_KEY to run them)", flush=True)
        else:
            # 9. AI: connect, model list, ping
            pop.click("[data-tab=ai]")
            pop.select_option("#ai-provider", "kado")
            pop.fill("#ai-key", AI_KEY)
            pop.click("#ai-save-btn")
            popup_sheet_confirm(pop)
            pop.wait_for_timeout(800)
            pop.click("#ai-list-btn")
            pop.wait_for_timeout(2500)
            options = pop.locator("#ai-model option").all_inner_texts()
            check("AI model list loads", "kado" in options, ", ".join(options))
            pop.select_option("#ai-model", "kado")
            pop.click("#ai-ping-btn")
            popup_sheet_confirm(pop)
            pop.wait_for_timeout(5000)
            check("AI ping connects and shows Connected", "Connected" in pop.locator("#ai-status").inner_text(), pop.locator("#ai-status").inner_text()[:80])

            # 10. AI rewrite (sirf sheet tak; "Use this" nahi dabaya)
            pop.click("[data-tab=queue]")
            pop.click("#quick-box summary")
            pop.fill("#quick-to", "Asha")
            pop.fill("#quick-text", "pay tds pls by 7th")
            pop.get_by_role("button", name="Improve with AI").first.click()
            pop.get_by_role("button", name="Fix wording").click()
            pop.wait_for_selector("dialog.sheet[open]", timeout=30000)
            check("AI rewrite shows before and after", "Use this wording?" in pop.locator("dialog.sheet h2").inner_text())
            pop.locator("dialog.sheet button", has_text="Keep mine").click()

        # 11. Lock aur unlock
        pop.click("#lock-btn")
        popup_sheet_confirm(pop)
        pop.wait_for_selector("#vault-view:not(.hidden)", timeout=8000)
        pop.fill("#vault-pass", PASS)
        pop.click("#vault-submit")
        pop.wait_for_selector("#main-view:not(.hidden)", timeout=8000)
        check("lock and unlock work", True)

        # 12. History mein sab actions
        pop.click("[data-tab=history]")
        log_text = pop.locator("#audit-list").inner_text()
        check("history records the actions", "set saved" in log_text.lower() or "deadline queued" in log_text.lower(), log_text[:100])

        ctx.close()

    failed = [r for r in results if not r[0]]
    print(f"\n{len(results) - len(failed)}/{len(results)} passed")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(run())
