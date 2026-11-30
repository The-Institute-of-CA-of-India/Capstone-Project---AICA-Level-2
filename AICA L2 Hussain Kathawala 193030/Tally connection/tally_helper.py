#!/usr/bin/env python3
"""
Tally helper - runs on the PC where TallyPrime is open.
It asks the invoicing web app every 15 seconds whether the Accountant has pressed
"Send to Tally", posts each waiting voucher to TallyPrime (localhost:9000), and reports
Tally's answer back. An invoice becomes Posted only when Tally confirms the voucher was created.

Nothing is opened to the internet: the helper only makes outgoing calls to the web app.
Sign in with the ACCOUNTANT user name and password (asked at start-up, never saved to disk).
Python 3.8+, standard library only.
"""
import getpass, json, os, re, sys, time, urllib.request, urllib.error, urllib.parse
from xml.sax.saxutils import unescape

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = os.path.join(HERE, "helper_config.txt")
TALLY_URL = os.environ.get("TALLY_URL", "http://127.0.0.1:9000")
POLL = int(os.environ.get("HELPER_POLL", "15"))


def decode(raw):
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", errors="replace")
    if b"\x00" in raw[:200]:
        return raw.decode("utf-16-le", errors="replace")
    return raw.decode("utf-8", errors="replace")


def log(m):
    print(time.strftime("%H:%M:%S ") + m, flush=True)


def app_url():
    if len(sys.argv) > 1:
        return sys.argv[1].strip()
    if os.path.exists(CFG):
        u = open(CFG, encoding="utf-8").read().strip()
        if u:
            return u
    u = input("Paste the web app link (the https://script.google.com/.../exec address): ").strip()
    open(CFG, "w", encoding="utf-8").write(u)
    return u


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


OPENER = urllib.request.build_opener(_NoRedirect)


class App:
    def __init__(self, url):
        self.url, self.token, self.user, self.pw = url, "", "", ""

    def call(self, method, path, body=None):
        data = json.dumps({"token": self.token, "method": method, "path": path, "body": body or {}}).encode("utf-8")
        # Google answers a POST with a redirect to the result: follow it ourselves with GET
        req = urllib.request.Request(self.url, data=data, method="POST", headers={"Content-Type": "text/plain;charset=utf-8"})
        try:
            r = OPENER.open(req, timeout=90)
        except urllib.error.HTTPError as e:
            if e.code in (301, 302, 303, 307, 308) and e.headers.get("Location"):
                r = OPENER.open(urllib.request.Request(urllib.parse.urljoin(self.url, e.headers["Location"]), method="GET"), timeout=90)
            else:
                raise RuntimeError("HTTP %s from %s - %s" % (e.code, self.url, e.read()[:200].decode("utf-8", "replace")))
        raw = r.read().decode("utf-8", "replace")
        try:
            return json.loads(raw)
        except ValueError:
            raise RuntimeError("The link did not return the app's data. Check it is the Web app link ending /exec, the deployment is a NEW VERSION of the latest Code.gs, and access is 'Anyone'. Reply started: " + raw[:150].replace("\n", " "))

    def login(self):
        r = self.call("POST", "/api/login", {"name": self.user, "password": self.pw})
        if r.get("code") != 200:
            raise RuntimeError((r.get("body") or {}).get("error", "Login failed"))
        self.token = r["body"]["token"]
        return r["body"]["user"]


def tally(xml=None):
    req = urllib.request.Request(TALLY_URL, data=xml.encode("utf-8") if xml is not None else None,
                                 method="POST" if xml is not None else "GET",
                                 headers={"Content-Type": "text/xml; charset=utf-8"} if xml is not None else {})
    with urllib.request.urlopen(req, timeout=60) as r:
        return decode(r.read())


def ledger_names(xml):
    names = set()
    for m in re.finditer(r'<LEDGER\b[^>]*\bNAME="([^"]*)"', xml, re.I):
        names.add(unescape(m.group(1)).strip().lower())
    for m in re.finditer(r'<NAME[^>]*>([^<]+)</NAME>', xml, re.I):
        names.add(unescape(m.group(1)).strip().lower())
    return names


def created_ok(reply):
    g = lambda k: int((re.search(r"<%s>\s*(\d+)\s*</%s>" % (k, k), reply, re.I) or [0, 0])[1])
    return g("CREATED") > 0 and g("ERRORS") == 0 and g("EXCEPTIONS") == 0


def post_job(app, job):
    state, text, err = "reply", "", ""
    try:
        tally()                                              # is Tally answering at all?
        party = (job.get("party") or "").strip().lower()
        if party and job.get("ledgersRequest") and job.get("ledgerXml"):
            names = ledger_names(tally(job["ledgersRequest"]))
            if names and party not in names:                 # customer ledger missing in Tally: create it first
                log("  Customer ledger '%s' not found in Tally - creating it" % job["party"])
                lr = tally(job["ledgerXml"])
                if not created_ok(lr):
                    text = lr                                # report the ledger error; voucher is not posted
                    raise StopIteration
                log("  Ledger created")
        text = tally(job["xml"])
    except StopIteration:
        pass
    except TimeoutError:
        state = "timeout"
    except urllib.error.URLError as e:
        state, err = ("timeout", "") if "timed out" in str(e) else ("unreachable", str(e.reason if hasattr(e, "reason") else e))
    except Exception as e:                                   # noqa
        state, err = "unreachable", str(e)
    r = app.call("POST", "/api/invoice/local-end", {"id": job["id"], "state": state, "text": text, "error": err})
    if r.get("code") == 200:
        log("%s -> %s" % (job["no"], r["body"]["invoice"]["status"].upper() + (" (" + r["body"]["invoice"].get("lastError", "") + ")" if r["body"]["invoice"].get("lastError") else "")))
    else:
        log("%s: could not report result: %s" % (job["no"], (r.get("body") or {}).get("error")))


def main():
    url = app_url()
    app = App(url)
    app.user = input("Accountant user name: ").strip()
    app.pw = getpass.getpass("Password (not shown): ")
    try:
        u = app.login()
    except Exception as e:
        print("Sign-in failed:", e)
        input("Press Enter to close")
        return
    log("Signed in as %s. Watching for vouchers to post (every %d s). Keep this window open." % (u["name"], POLL))
    while True:
        try:
            r = app.call("GET", "/api/helper/pending")
            if r.get("code") == 401:
                app.login()
                continue
            if r.get("code") != 200:
                log("Server said: %s" % (r.get("body") or {}).get("error"))
            else:
                for job in r["body"]["jobs"]:
                    log("Posting %s ..." % job["no"])
                    post_job(app, job)
        except Exception as e:
            log("Cannot reach the web app (%s). Will retry." % e)
        time.sleep(POLL)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
