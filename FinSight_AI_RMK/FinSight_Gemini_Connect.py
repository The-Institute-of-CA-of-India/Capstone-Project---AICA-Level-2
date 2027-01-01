"""FinSight AI: masked API connection check and local app launcher."""
import json
import os
import re
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox

BASE = "https://generativelanguage.googleapis.com/v1beta"
PREFERRED = "gemini-helium"

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def redact(value, key):
    s = str(value).replace(key, "[key hidden]") if key else str(value)
    s = re.sub(r"AIza[A-Za-z0-9_-]{20,}", "[key hidden]", s)
    s = re.sub(r"(?i)([?&]key=)[^&\s]+", r"\1[hidden]", s)
    s = re.sub(r"(?i)(projects/)[a-z0-9_-]+", r"\1[hidden]", s)
    return s[:1200]

def api(key, path, payload=None):
    headers = {"Accept": "application/json", "x-goog-api-key": key}
    body = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(BASE + path, data=body, headers=headers)
    try:
        with urllib.request.build_opener(NoRedirect()).open(req, timeout=60) as response:
            return response.status, json.loads(response.read(2_000_000)), ""
    except urllib.error.HTTPError as exc:
        content_type = exc.headers.get("Content-Type", "unknown")
        try:
            err = json.loads(exc.read(128000)).get("error", {})
            detail = " ".join(str(err.get(k, "")) for k in ("status", "message") if err.get(k))
            detail = detail or "No detailed error supplied."
        except (ValueError, AttributeError, TypeError):
            detail = "Non-JSON error response; could originate from a proxy or gateway."
        return exc.code, {}, redact(f"{exc.reason} | Response type: {content_type}\n{detail}", key)
    except (urllib.error.URLError, OSError, ValueError) as exc:
        return None, {}, redact(str(exc), key)

def models_for_text(data):
    names = []
    for m in data.get("models", []):
        name = m.get("name", "").removeprefix("models/")
        if (name.startswith("gemini") and "generateContent" in m.get("supportedGenerationMethods", [])
            and not re.search(r"audio|tts|embedding|image|robotics|live|translate", name, re.I)):
            names.append(name)
    return names

def validate_key(key):
    return bool(key) and all(33 <= ord(c) <= 126 for c in key) and not any(c in key for c in "'\"")

def run():
    root = tk.Tk()
    root.title("FinSight AI — Secure Gemini connection")
    root.geometry("690x520")
    root.minsize(600,480)
    box = ttk.Frame(root,padding=20)
    box.pack(fill="both",expand=True)
    ttk.Label(box,text="Secure Gemini connection",font=("Segoe UI",18,"bold")).pack(anchor="w")
    ttk.Label(box,text="Paste the complete Google AI Studio API key. It remains masked and is never saved to disk.",wraplength=620).pack(anchor="w",pady=(6,12))
    value=tk.StringVar()
    entry=ttk.Entry(box,textvariable=value,show="•")
    entry.pack(fill="x"); entry.focus_set()
    actions=ttk.Frame(box); actions.pack(fill="x",pady=8)
    model=tk.StringVar(value=PREFERRED)
    ttk.Label(box,text="Model for optional generation test").pack(anchor="w",pady=(4,0))
    combo=ttk.Combobox(box,textvariable=model,values=[PREFERRED],width=35)
    combo.pack(anchor="w",pady=4)
    output=tk.Text(box,wrap="word",height=13,font=("Segoe UI",10))
    output.pack(fill="both",expand=True,pady=7)
    output.configure(state="disabled")
    state={"busy":False,"tested":False,"test_key":None}
    def report(text):
        output.configure(state="normal")
        output.delete("1.0","end"); output.insert("1.0",text)
        output.configure(state="disabled")
    def invalidate(*_):
        state["tested"]=False; state["test_key"]=None; launch.configure(state="disabled")
    def on_paste():
        try:
            value.set(root.clipboard_get().strip())
            entry.focus_set()
        except tk.TclError:
            messagebox.showinfo("Clipboard","Copy the full API key from Google AI Studio first.")
    def busy(flag):
        state["busy"]=flag
        for w in (list_button,gen,paste_button,entry,combo):
            w.configure(state="disabled" if flag else "normal")
        launch.configure(state="normal" if not flag and state["tested"] else "disabled")
    def submit(generation=False):
        key=value.get().strip()
        if not validate_key(key):
            report("Enter the complete API key only. Remove quotation marks, spaces or line breaks. Do not copy the key name or a code snippet.")
            return
        m=model.get().strip().removeprefix("models/")
        if generation and not re.fullmatch(r"[A-Za-z0-9._-]+",m):
            report("Invalid model ID.");return
        if generation and not messagebox.askyesno("Generation request","Send one tiny test prompt to Google? No financial data will be sent. This may count against quota or incur costs if billing is enabled."):
            return
        state["tested"]=False;state["test_key"]=None;busy(True)
        report("Contacting Google. Please wait...")
        def worker():
            if generation:
                status, data, detail = api(key,"/models/"+m+":generateContent", {
                    "contents":[{"role":"user","parts":[{"text":"Reply in two words: Connection OK."}]}],
                    "generationConfig":{"maxOutputTokens":1024}
                })
                result=("generation",status,data,detail,m)
            else:
                status,data,detail=api(key,"/models")
                result=("list",status,data,detail,m)
            try: root.after(0,lambda: finish(result,key))
            except (RuntimeError,tk.TclError): pass
        threading.Thread(target=worker,daemon=True).start()
    def finish(result,key):
        kind,status,data,detail,m=result
        if status==200 and isinstance(data,dict):
            if kind=="list":
                names=models_for_text(data)
                combo.configure(values=names)
                if PREFERRED in names: model.set(PREFERRED)
                elif names: model.set(names[0])
                report("PASS — model list returned HTTP 200.\nAPI key accepted for listing.\nModels on first page: "+(", ".join(names) or "No matching text models on this page.")+"\n\nClick Test short generation to verify actual model access.")
            else:
                texts=[str(part.get("text","")) for cand in data.get("candidates",[]) for part in cand.get("content",{}).get("parts",[]) if not part.get("thought")]
                response=" ".join(texts).strip()
                if response:
                    state["tested"]=True;state["test_key"]=key
                    report("PASS — generation returned HTTP 200.\nModel: "+m+"\nResponse: "+redact(response,key)+"\n\nClick Launch FinSight. In AI & review, enter model "+m+" explicitly.")
                else:
                    report("HTTP 200, but no visible text was returned. Generation is not confirmed. Try a different listed text model.")
        else:
            report("FAIL — "+("generation" if kind=="generation" else "model listing")+"\nHTTP status: "+str(status or "network error")+"\n"+detail+"\n\nShare only the status and this redacted message, never the key.")
        busy(False)
    def open_app():
        key=value.get().strip()
        if not state["tested"] or key!=state["test_key"]:
            report("Test short generation first.");return
        app=Path(__file__).resolve().with_name("app.py")
        if not app.exists():
            report("Cannot find app.py. Place this utility inside your extracted FinSight_AI folder.");return
        env=dict(os.environ);env["GEMINI_API_KEY"]=key
        try:
            subprocess.Popen([sys.executable,str(app)],cwd=str(app.parent),env=env)
        except OSError:
            report("Could not start app.py. Confirm setup and re-run.");return
        value.set("");state["test_key"]=None;root.destroy()
    paste_button=ttk.Button(actions,text="Paste key",command=on_paste);paste_button.pack(side="left",padx=(0,6))
    list_button=ttk.Button(actions,text="Test API key / list models",command=submit);list_button.pack(side="left",padx=6)
    gen=ttk.Button(actions,text="Test short generation",command=lambda:submit(True));gen.pack(side="left",padx=6)
    launch=ttk.Button(box,text="Launch FinSight",command=open_app,state="disabled")
    launch.pack(anchor="w",pady=4)
    value.trace_add("write",invalidate)
    model.trace_add("write",invalidate)
    report("Paste the key, then test API key / list models.\nThe generation test uses a small generic prompt only, never financial data.")
    root.mainloop()

if __name__=="__main__":
    run()
