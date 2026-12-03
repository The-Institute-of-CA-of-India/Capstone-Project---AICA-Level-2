"""A small LOCAL imitation of the GST Portal flow used only for tests (never the real portal)."""
import threading
import zipfile
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PAGES = {
    "index.html": '<a href="services/login.html">Login</a>',
    "services/login.html": """
<label for=u>Username</label><input id=u>
<label for=p>Password</label><input id=p type=password>
<input id=captcha placeholder="Enter Characters shown below">
<button id=login onclick="location.href='auth/fowelcome.html'">LOGIN</button>
<script>/* simulates the user typing the CAPTCHA and clicking LOGIN */
setInterval(()=>{ if(u.value && p.value){ captcha.value='AB12'; setTimeout(()=>login.click(), 1500);} }, 1000);
</script>""",
    "services/auth/fowelcome.html": """
<style>.m ul{display:none}.m:hover>ul{display:block}</style>
<a href=#>Logout</a>
<ul><li class=m><a href=#>Services</a><ul><li class=m><a href=#>Returns</a>
<ul><li><a href="../../returns2/auth/annualreturn.html">Annual Return</a></li></ul></li></ul></li></ul>""",
    "returns2/auth/annualreturn.html": """
<a href=#>Logout</a>
<label for=fy>Financial Year</label><select id=fy><option>Select</option><option>2024-25</option>
<option>2025-26</option></select>
<button onclick="tile.style.display='block'">SEARCH</button>
<div id=tile style="display:none">
<div><h4>Annual Return GSTR-9</h4><button onclick="location.href='../../returns/auth/gstr9.html'">PREPARE-ONLINE</button>
<button onclick="document.body.innerHTML+='WRONG-OFFLINE'">PREPARE OFFLINE</button></div>
<div><h4>Reconciliation Statement GSTR-9C</h4><button onclick="document.body.innerHTML+='WRONG-9C'">INITIATE-FILING</button>
<button>PREPARE OFFLINE</button></div></div>""",
    "returns/auth/gstr9.html": """
<a href=#>Logout</a><p>Do you want to file Nil return for the financial year?</p>
<input type=radio name=nil id=y value=Y><label for=y>Yes</label>
<input type=radio name=nil id=n value=N><label for=n>No</label>
<button onclick="if(n.checked){location.href='gstr9dash.html'}else{document.body.innerHTML+='WRONG'}">NEXT</button>""",
    "returns/auth/gstr9dash.html": """
<a href=#>Logout</a><button>COMPUTE LIABILITIES</button>
<a href="t8a.zip" download><button>DOWNLOAD TABLE 8A DOCUMENT DETAILS</button></a>""",
}


GENERATING_DASH = """
<a href=#>Logout</a><button>COMPUTE LIABILITIES</button>
<button id=dl onclick="
  if(!confirm('Do you want to download Table 8A document details?')) return;
  let n = Number(localStorage.getItem('clicks')||0) + 1; localStorage.setItem('clicks', n);
  if(n < 2){ msg.innerText='Your request for generating the Table 8A document has been accepted. Please try after some time.'; }
  else { msg.innerHTML='<a href=t8a.zip download>Click here to download - File 1</a>'; }
">DOWNLOAD TABLE 8A DOCUMENT DETAILS</button><div id=msg></div>"""


def serve(root: Path, table8a_xlsx: Path, generating: bool = False):
    pages = dict(PAGES)
    if generating:
        pages["returns/auth/gstr9dash.html"] = GENERATING_DASH
    for rel, html in pages.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(f"<html><body>{html}</body></html>")
    with zipfile.ZipFile(root / "returns/auth/t8a.zip", "w") as zf:
        zf.write(table8a_xlsx, "GSTR9_Table8A_Document.xlsx")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=str(root)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}/"
