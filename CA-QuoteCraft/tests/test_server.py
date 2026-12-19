import sys, threading
from pathlib import Path
from http.server import ThreadingHTTPServer
from urllib.request import urlopen
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import Handler
server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
threading.Thread(target=server.serve_forever,daemon=True).start()
try:
    page=urlopen(f"http://127.0.0.1:{server.server_port}/").read()
    assert b"QuoteCraft" in page and b"Service Master Library" in page
    assert b"Draft with local AI" not in page
    print("PASS: local app serving; no AI integration required.")
finally:
    server.shutdown();server.server_close()
