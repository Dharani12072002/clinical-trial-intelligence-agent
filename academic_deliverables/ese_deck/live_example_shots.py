"""Live screenshots of the running app for the deck's "Example: query and output" boxes.

Needs the app running at http://127.0.0.1:8000 (uvicorn backend.app.main:app). For each example it
opens the page in a separate headless Edge, types the question into the input box, clicks
"Run Clinical Analysis", waits for the live answer (Gemini), and captures the panel the slide needs
with the Chrome DevTools Protocol. Nothing on the page is changed; the image is only cropped.
It also saves the answer text and trace shown on the page to live_examples.json.

Usage:  py -3.11 live_example_shots.py [M1 M2 M3 M4]
"""
import json
import subprocess
import sys
import tempfile
import time
import urllib.request
from base64 import b64decode
from pathlib import Path

import websocket  # websocket-client

HERE = Path(__file__).resolve().parent
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
APP = "http://127.0.0.1:8000/"
PORT = 9333

# JS expressions returning the elements whose combined box is captured.
CARD = "el => el.closest('.card')"
SHOTS = {
    # Retrieved chunks: card header and the top-ranked chunk (wide two-column layout).
    "M1": ("What was the primary outcome result for semaglutide in the SUSTAIN-6 trial?", 1366,
           "[document.querySelector('#evidenceList').closest('.card').querySelector('.card-header'),"
           " ...[...document.querySelectorAll('#evidenceList .evidence-box')].slice(0, 1)]",
           "ex_m1_live_chunks.png"),
    # Answer: header and the answer text, down to the Sources heading (single-column layout).
    "M2": ("In the GRADE study, which drugs were most effective at achieving and maintaining the target "
           "glycated hemoglobin level?", 820,
           "(() => { const a = document.getElementById('finalAnswer');"
           " const head = a.closest('.card').querySelector('.card-header');"
           " const kids = [...a.children]; const stop = kids.findIndex(k => /^Sources/.test(k.innerText));"
           " return [head, ...kids.slice(0, stop < 0 ? kids.length : stop)]; })()",
           "ex_m2_live_answer.png"),
    # Trace: the calculator row and the verifier row (adjacent on the page).
    "M3": ("What was the absolute risk reduction and number needed to treat for the primary outcome in the "
           "LEADER trial?", 820,
           "[...document.querySelectorAll('#workflowSteps .step-item')]"
           ".filter(r => /^TOOL\s*calculate_|Verification Agent/.test(r.innerText))",
           "ex_m3_live_tools.png"),
    # Off-topic question: the whole trace card.
    "M4": ("Who won the 2022 FIFA World Cup?", 820,
           "[document.getElementById('workflowSteps').closest('.card')]",
           "ex_m4_live_refusal.png"),
}


class Tab:
    def __init__(self, ws_url):
        self.ws = websocket.create_connection(ws_url, timeout=180, suppress_origin=True)
        self.n = 0

    def call(self, method, **params):
        self.n += 1
        self.ws.send(json.dumps({"id": self.n, "method": method, "params": params}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == self.n:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error']}")
                return msg.get("result", {})

    def js(self, expr):
        r = self.call("Runtime.evaluate", expression=expr, returnByValue=True, awaitPromise=True)
        return r.get("result", {}).get("value")


def wait(tab, expr, timeout, step=0.5):
    end = time.time() + timeout
    while time.time() < end:
        if tab.js(expr):
            return True
        time.sleep(step)
    raise TimeoutError(expr)


def shoot(tab, key):
    question, width, elements_js, out_name = SHOTS[key]
    tab.call("Emulation.setDeviceMetricsOverride", width=width, height=900, deviceScaleFactor=2, mobile=False)
    tab.call("Page.navigate", url=APP)
    time.sleep(1)
    wait(tab, "document.readyState === 'complete' && !!document.getElementById('runBtn')", 30)

    # Type the question and click the button, like a user.
    tab.js("document.getElementById('questionInput').focus()")
    tab.call("Input.insertText", text=question)
    x, y = tab.js("(() => { const r = document.getElementById('runBtn').getBoundingClientRect();"
                  " return [r.x + r.width / 2, r.y + r.height / 2]; })()")
    for kind in ("mousePressed", "mouseReleased"):
        tab.call("Input.dispatchMouseEvent", type=kind, x=x, y=y, button="left", clickCount=1)
    wait(tab, "document.getElementById('runBtn').disabled", 10, 0.1)
    t0 = time.time()
    wait(tab, "!document.getElementById('runBtn').disabled", 300)
    print(f"{key}: answered in {time.time() - t0:.1f} s")
    time.sleep(0.5)

    rect = tab.js(
        f"(() => {{ const els = ({elements_js}).filter(Boolean);"
        " const rs = els.map(e => e.getBoundingClientRect()); const pad = 10;"
        " const x0 = Math.min(...rs.map(r => r.left)) - pad, y0 = Math.min(...rs.map(r => r.top)) - pad;"
        " const x1 = Math.max(...rs.map(r => r.right)) + pad, y1 = Math.max(...rs.map(r => r.bottom)) + pad;"
        " return {x: x0 + scrollX, y: y0 + scrollY, width: x1 - x0, height: y1 - y0, n: els.length}; })()")
    if not rect or not rect["n"]:
        raise RuntimeError(f"{key}: nothing to capture")
    clip = {k: rect[k] for k in ("x", "y", "width", "height")} | {"scale": 1}
    png = tab.call("Page.captureScreenshot", format="png", clip=clip, captureBeyondViewport=True)["data"]
    (HERE / out_name).write_bytes(b64decode(png))

    shown = tab.js("({answer: document.getElementById('finalAnswer').innerText,"
                   " trace: document.getElementById('workflowSteps').innerText,"
                   " verification: document.getElementById('verificationContent').innerText,"
                   " elapsed: document.getElementById('elapsedTime').innerText,"
                   " chunks: [...document.querySelectorAll('#evidenceList .evidence-box')]"
                   "   .map(b => b.firstElementChild.innerText)})")
    return {"question": question, "image": out_name, **shown}


def main(keys):
    urllib.request.urlopen(APP + "api/health", timeout=10)  # fails fast if the app is not running
    log_path = HERE / "live_examples.json"
    log = json.loads(log_path.read_text(encoding="utf-8")) if log_path.exists() else {}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        edge = subprocess.Popen([EDGE, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                                 f"--remote-debugging-port={PORT}", f"--user-data-dir={tmp}", "about:blank"])
        try:
            for _ in range(40):
                try:
                    pages = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json", timeout=2))
                    page = next(p for p in pages if p["type"] == "page")
                    break
                except Exception:
                    time.sleep(0.5)
            tab = Tab(page["webSocketDebuggerUrl"])
            for i, key in enumerate(keys):
                if i:
                    time.sleep(15)  # stay under the free-tier per-minute request limit
                log[key] = shoot(tab, key) | {"captured_at": time.strftime("%Y-%m-%d %H:%M:%S")}
                log_path.write_text(json.dumps(log, indent=2, ensure_ascii=False), encoding="utf-8")
        finally:
            edge.terminate()


if __name__ == "__main__":
    main(sys.argv[1:] or list(SHOTS))
