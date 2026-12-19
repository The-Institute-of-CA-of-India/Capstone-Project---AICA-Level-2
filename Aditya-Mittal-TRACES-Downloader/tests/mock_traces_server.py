"""Tiny mock of the TRACES pages used to exercise the Playwright driver offline.
It imitates the general flow (login+captcha, Downloads menu, period selection,
KYC, success page with request number, Requested Downloads table, HTTP download).
It is NOT a copy of the real site's markup."""
import datetime, http.server, io, threading, urllib.parse, zipfile

PAGE = "<html><body>{menu}{body}</body></html>"
MENU = ('<div id="menu"><a href="#">Downloads</a> | <a href="/form16a">Form 16A</a> | <a href="/form16">Form 16</a> | '
        '<a href="/form131">Form 131</a> | <a href="/reqdl">Requested Downloads</a> | <a href="/logout">Logout</a> Welcome</div>')
STATE = {"seq": 7000000, "reqs": []}
REAL_ZIP = {"path": None}   # set by tests/full_chain_check.py


# ---------------------------------------------------------------- new portal imitation (Flutter-like)
# Elements only appear after the hidden 'flt-semantics-placeholder' is clicked, exactly like the
# real portal; options are leaf <flt-semantics> nodes; inputs carry aria-labels.
NEW_JS = r"""
<html><body><flt-glass-pane></flt-glass-pane>
<flt-semantics-placeholder role="button" aria-label="Enable accessibility" style="position:absolute;left:-1px;top:-1px;width:1px;height:1px"></flt-semantics-placeholder>
<div id="root"></div>
<script>
const S = (role, text, onclick, extra) => { const e = document.createElement('flt-semantics');
  if (role) e.setAttribute('role', role); e.innerText = text; e.style.display='block'; e.style.padding='4px';
  e.style.minHeight='20px'; if (onclick) e.addEventListener('click', onclick); Object.assign(e, extra||{}); return e; };
const root = () => document.getElementById('root');
const add = e => { root().appendChild(e); return e; };
const st = JSON.parse(sessionStorage.getItem('st') || '{"reqs":[]}');
const save = () => sessionStorage.setItem('st', JSON.stringify(st));
// dates relative to today, so the imitation never goes stale (dd-Mon-yyyy as TRACES shows them)
const D = n => { const d = new Date(Date.now() + n * 864e5);
  return String(d.getDate()).padStart(2, '0') + '-' + ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][d.getMonth()] + '-' + d.getFullYear(); };
/*SEED*/
// real portal: requests made weeks ago stay listed as 'Downloaded on <old date>' with no Download button
if (typeof SEED_OLD !== 'undefined' && !st.seeded) { st.seeded = 1;
  st.reqs.push(['131', '2026-27', 'Q1', 1, 0, 1, 'old'], ['131', '2026-27', 'Q2', 1, 0, 1, 'old']); save(); }
function menu() {
  add(S('button', 'Profile, Dropdown, Collapsed', () => add(S('button','Logout', () => { location = '/auth/login/loginScreen'; }))));
  add(S('button', 'Downloads Submenu collapsed 6 of 8', () =>
      add(S('', 'Download TDS/TCS Certificate link 4 of 8', () => location = '/auth/generateDownloadForm16Traces/generateDownloadForm16'))));
  add(S('button', 'Compliance under Income-tax Act, 1961 link 8 of 8', () =>
      add(S('button', 'Proceed', () => window.open('/olddash', '_blank')))));
}
// entries are labelled the old way ('Form No. 131 not selected 1 of 2') or, as TRACES does since
// Dec 2026, with commas ('2026-27, not selected, 1 of 1') - the driver must handle both.
// style 'live' behaves like the live portal on 19-Dec-2026: while the list is open the page has NO
// accessibility layer at all (nothing to read or click) - only the keyboard works (arrows + Enter).
function combo(label, opts, key, style) {
  const b = add(S('button', (st[key] ? st[key] + ', selected. ' : 'Select ' + label + ', selected. ') + label + ' , is required, , combo box, collapsed', () => {
    if (style !== 'live') {
      opts.forEach((o, i) => add(S('', o + (style ? ', not selected, ' : ' not selected ') + (i+1) + ' of ' + opts.length, () => { st[key] = o; save(); render(); })));
      return; }
    root().innerHTML = '';                        // list open: accessibility layer gone
    let idx = Math.max(0, opts.indexOf(st[key]));   // like TRACES: first (or chosen) entry highlighted
    const onKey = ev => {
      if (ev.key === 'ArrowDown') idx = Math.min(opts.length - 1, idx + 1);
      else if (ev.key === 'ArrowUp') idx = Math.max(0, idx - 1);
      else if (ev.key === 'Escape') { document.removeEventListener('keydown', onKey); render(); }
      else if (ev.key === 'Enter' && idx >= 0) { document.removeEventListener('keydown', onKey); st[key] = opts[idx]; save(); render(); }
    };
    setTimeout(() => document.addEventListener('keydown', onKey), 0);
  }));
}
async function realDownload(r) {
  r[5] = 1; save();
  const resp = await fetch('/tdscertificatesservice/streamFile?token=abc');
  const blob = new Blob([await resp.arrayBuffer()], {type: 'application/zip'});
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob);
  a.download = `JBPxxxxx7A_FORM${r[0]}_2026_${r[2]}_252810837_1.zip_11186256.zip`; a.click();
}
function render() {
  root().innerHTML = '';
  const p = location.pathname;
  if (p.includes('loginScreen')) {
    const mk = (lbl, type) => { const i = document.createElement('input'); i.type = type; i.setAttribute('aria-label', lbl);
      i.addEventListener('input', chk); root().appendChild(i); return i; };
    const u = mk('Enter Your User ID\nEnter TAN', 'text'), pw = mk('Enter Your Password, Required\nEnter Password', 'password');
    const img = S('img', ''); img.style.width = '300px'; img.style.height = '40px'; img.style.display = 'inline-block';
    root().appendChild(img); const ra = S('button','Read Aloud'); ra.style.display='inline-block'; root().appendChild(ra);
    add(S('button', 'Refresh CAPTCHA')); const c = mk('Verification Code, Required\nEnter Verification Code', 'text');
    const outer = add(S('button', '')); const btn = S('button', 'Login', () => {
      if (btn.getAttribute('aria-disabled') === 'true') return;
      if (c.value !== 'OK12') { add(S('', 'Please enter a valid verification code')); return; }
      if (pw.value !== 'goodpw') { add(S('', 'User ID or Password is incorrect. 2 attempts remaining.')); return; }
      if (u.value === 'SLOW') { setTimeout(() => location = '/auth/deductor-dashboard/deductorDashboard', 20000); return; }
      if (localStorage.getItem('loggedIn') === '1') {   // real portal: session open elsewhere
        // live TRACES (Dec 2026): the dialog's wording is NOT in the accessibility tree, only its buttons
        add(S('button', 'Cancel', () => render()));
        add(S('button', 'Continue', () => {   // live TRACES: then a password-expiry notice, still on /login
          root().innerHTML = '';
          add(S('', 'Your password is set to expire on 28th Sep 2026. Kindly update it to keep your account active.'));
          add(S('button', 'Update Password', () => { document.title = 'WRONG: update password clicked'; }));
          add(S('button', 'OK', () => location = '/auth/deductor-dashboard/deductorDashboard')); }));
        return; }
      localStorage.setItem('loggedIn', '1');
      location = '/auth/deductor-dashboard/deductorDashboard'; });
    btn.setAttribute('aria-disabled', 'true'); outer.appendChild(btn);
    function chk() { btn.setAttribute('aria-disabled', (u.value && pw.value && c.value) ? 'false' : 'true'); }
    return;
  }
  menu();
  if (p.includes('generateDownloadForm16')) {
    combo('Form Type', ['Form No. 131', 'Form No. 133'], 'form');
    combo('Tax year', ['2026-27'], 'year', 'commas');
    combo('Quarter', ['Q1', 'Q2', 'Q3', 'Q4'], 'q', 'live');
    add(S('radio', 'PAN')); add(S('radio', 'All PANs', () => { st.all = 1; save(); render(); }));
    if (st.q === 'Q3') st.toast = 'No statement is available for the selected period. Please choose a valid period to generate the certificate.';
    if (st.toast) add(S('', st.toast));   // stays on screen (sticky) until the page is reloaded
    const dup = st.reqs.some(r => r[6] !== 'old' && 'Form No. ' + r[0] === st.form && r[1] === st.year && r[2] === st.q);
    if (st.all && dup) { const b = add(S('button', 'Initiate Request')); b.setAttribute('aria-disabled', 'true'); }
    else if (st.all) add(S('button', 'Initiate Request', () => {
      if (st.q === 'Q4') {   // real portal: return for the quarter not filed
        st.all = 0; save(); render(); add(S('button', 'No data available for the selected quarter. Return not filed.')); return; }
      st.reqs.push([st.form.replace('Form No. ', ''), st.year, st.q, 0, Date.now()]); st.all = 0; st.form = st.year = st.q = ''; save(); render();
      add(S('button', 'Request Initiated for Form 131')); }));
    add(S('button', 'Reset', () => { st.form = st.year = st.q = ''; st.all = 0; save(); render(); }));
    add(S('button', 'View All Initiated Requests', () => {
      // real portal: a dialog with one labelled card (group) per request, its Download button below it
      st.reqs.slice().reverse().forEach((r, i) => {
        const g = document.createElement('flt-semantics'); g.setAttribute('role', 'group');
        const ready = r[3] === 1 || (r[4] && Date.now() - r[4] > 5000);   // server side: ready after ~5 s
        g.setAttribute('aria-label', (`Tax Year Tax Year ${r[1]} ${r[1]} Download Form Form ${r[0]} ${r[0]} Quarter Quarter ${r[2]} ${r[2]} Date of Request Date of Request ${D(0)} ${D(0)} Status Status ` + (r[6] === 'old' ? 'Downloaded on ' + D(-45) : ready ? (r[5] ? 'Downloaded on ' + D(0) : 'Ready for Download | Link Valid till ' + D(7)) : 'Request Initaited')).replace(/ (?=Form Form|Quarter Quarter|Date of Request Date|Status Status)/g, '\n'));   // live labels have line breaks
        g.style.display = 'block'; g.style.minHeight = '40px';
        root().appendChild(g);
        // live TRACES (Dec 2026): the Download button is NOT inside the card but drawn right below it
        if (ready && r[6] !== 'old') add(S('button', 'Download', () => realDownload(r))); });
      add(S('button', 'Next', null, {})).setAttribute('aria-disabled', 'true');
      add(S('button', 'Cancel', () => render()));
    }));
    if (st.reqs.length) { const r = st.reqs[st.reqs.length - 1];
      add(S('', 'Form')); add(S('', r[0]));
      add(S('button', 'Refresh', () => { r[3] = 1; save(); render(); }));   // status updates on Refresh
      ['Tax Year', 'Quarter', 'Date of Request', 'Status', r[1], r[2], D(0),
       r[6] === 'old' ? 'Downloaded on ' + D(-45) : r[3] ? 'Ready for Download | Link Valid till ' + D(7) : 'Request Initaited'].forEach(t => add(S('', t)));
      if (r[3] && r[6] !== 'old') add(S('button', 'Download', () => realDownload(r))); }
    // (statuses are rendered once: an open View All box keeps showing old values, like the real portal)
  }
}
if (performance.getEntriesByType('navigation')[0].type === 'reload') { st.toast = ''; st.form = st.year = st.q = ''; st.all = 0; save(); }
document.querySelector('flt-semantics-placeholder').addEventListener('click', e => { e.target.remove(); render(); });
</script></body></html>"""

class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, html, ctype="text/html", status=200):
        b = html.encode() if isinstance(html, str) else html
        self.send_response(status); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(b)))
        if ctype == "application/zip": self.send_header("Content-Disposition", 'attachment; filename="cert.zip"')
        self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        u = urllib.parse.urlparse(self.path); q = dict(urllib.parse.parse_qsl(u.query))
        p = u.path
        if p.startswith("/auth/login") and STATE.get("blank_logins", 0) > 0:
            STATE["blank_logins"] -= 1       # imitate a portal page that does not render in the background
            return self.send("<html><body>Loading...</body></html>")
        if p.startswith("/auth/"):
            return self.send(NEW_JS.replace("/*SEED*/", "const SEED_OLD = true;" if STATE.get("old_expired") else ""))
        if p == "/olddash":
            return self.send(PAGE.format(menu=MENU, body="<h3>Old TRACES dashboard</h3>"))
        if p == "/app/login.xhtml":
            err = '<span class="ui-messages-error">Invalid verification code</span>' if q.get("e") == "cap" else (
                  '<span class="ui-messages-error">Invalid User Id or Password</span>' if q.get("e") == "pw" else "")
            return self.send(PAGE.format(menu="", body=err + '<form action="/dologin">User Id <input id="userId" name="u">'
                   'Password <input id="psw" type="password" name="p"> TAN <input id="tanpan" name="t">'
                   '<img id="captchaImg" src="/cap.png" width="120" height="40"><input id="captcha" name="c">'
                   '<button id="clickLogin" type="submit">Login</button></form>'))
        if p == "/cap.png":
            import base64
            return self.send(base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="), "image/png")
        if p == "/dologin":
            if q.get("c") != "OK12": return self.redirect("/app/login.xhtml?e=cap")
            if q.get("p") != "goodpw": return self.redirect("/app/login.xhtml?e=pw")
            return self.send(PAGE.format(menu=MENU, body="<h3>Dashboard</h3>"))
        if p in ("/form16a", "/form131", "/form16"):
            quarter = "" if p == "/form16" else ('<select id="quarter" name="q"><option>--</option><option>Q1</option><option>Q2</option>'
                       '<option>Q3</option><option>Q4</option></select><select id="formType" name="ft"><option>--</option>'
                       '<option>26Q</option><option>27Q</option><option>140</option><option>144</option></select>')
            return self.send(PAGE.format(menu=MENU, body=f'<form action="/kyc"><label><input type="radio" name="b"> Bulk PAN</label>'
                   '<select id="financialYear" name="fy"><option>--</option><option>2023-24</option><option>2024-25</option>'
                   f'<option>2025-26</option><option>2026-27</option></select>{quarter}<button type="submit">Go</button></form>'))
        if p == "/kyc":
            if q.get("fy") == "2023-24":
                return self.send(PAGE.format(menu=MENU, body='<span class="ui-messages-error">No statement filed for the selected period</span>'))
            return self.send(PAGE.format(menu=MENU, body='<h4>KYC Validation</h4><form action="/submitkyc">Token Number <input id="tokenNo" name="tok">'
                   'BSR <input id="bsrCode" name="bsr"> Date <input id="challanDate" name="d"> Serial <input id="challanSerial" name="s">'
                   'Amount <input id="challanAmt" name="a"> <input id="pan1" name="pan1"><input id="panAmt1" name="pa1">'
                   f'<input type="hidden" name="desc" value="{q.get("fy")} {q.get("q","Q4")} {q.get("ft","24Q")}">'
                   '<button type="submit">Proceed</button></form>'))
        if p == "/submitkyc":
            if q.get("tok") != "TKN1":
                return self.send(PAGE.format(menu=MENU, body='<span class="ui-messages-error">KYC details do not match</span><h4>Token Number</h4>'))
            STATE["seq"] += 1; STATE["reqs"].append((str(STATE["seq"]), q.get("desc")))
            return self.send(PAGE.format(menu=MENU, body=f"<p>Your request has been submitted successfully. Request Number is {STATE['seq']}</p>"))
        if p == "/reqdl":
            rows = "".join(f'<tr><td><input type="radio" name="r" value="{n}"></td><td>{datetime.date.today():%d-%b-%Y}</td><td>{n}</td><td>{d}</td>'
                           f'<td>{"Available" if i % 2 == 0 else "Submitted"}</td></tr>' for i, (n, d) in enumerate(STATE["reqs"]))
            return self.send(PAGE.format(menu=MENU, body='<label><input type="radio" name="v"> View All</label><button>Go</button>'
                   f'<table id="downloadTable"><thead><tr><th></th><th>Request Date</th><th>Request Number</th><th>Details</th><th>Status</th></tr></thead>'
                   f'<tbody>{rows}</tbody></table><button onclick="location.href=\'/zip\'">HTTP Download</button>'))
        if p == "/tdscertificatesservice/streamFile":
            if REAL_ZIP.get("path"):   # full-chain check: serve a real TRACES ZIP for the PDF utility
                return self.send(open(REAL_ZIP["path"], "rb").read(), "application/octet-stream")
            buf = io.BytesIO(); zipfile.ZipFile(buf, "w").writestr("x.txt", "cert"); return self.send(buf.getvalue(), "application/octet-stream")
        if p == "/zip":
            buf = io.BytesIO(); zipfile.ZipFile(buf, "w").writestr("x.txt", "cert"); return self.send(buf.getvalue(), "application/zip")
        if p == "/logout": return self.redirect("/app/login.xhtml")
        self.send("nf", status=404)
    def redirect(self, to):
        self.send_response(302); self.send_header("Location", to); self.end_headers()

def start(port=8765):
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
