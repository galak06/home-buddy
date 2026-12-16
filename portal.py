"""A small web page on the Mac: the live camera, the models, and what was said (http://127.0.0.1:8765)."""
import csv
import html
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2

import config
import memory
import openrouter
import spending

frame = None  # the annotated camera view; main.py sets it every frame
PORT = 8765

PAGE = """<!doctype html><html lang="he" dir="rtl"><head><meta charset="utf-8"><title>שרה</title>
<style>
body{font-family:-apple-system,system-ui,sans-serif;margin:0;background:#111;color:#eee}
header{padding:12px 20px;background:#1b1b1b;display:flex;gap:12px;align-items:center;flex-wrap:wrap}
h1{font-size:20px;margin:0 0 0 12px}.pill{background:#2a2a2a;border-radius:12px;padding:4px 10px;font-size:13px}
main{display:grid;grid-template-columns:minmax(0,3fr) minmax(320px,2fr);gap:16px;padding:16px}
img{width:100%;border-radius:8px;background:#000}h2{font-size:15px;margin:0 0 8px}
.box{background:#1b1b1b;border-radius:8px;padding:12px;margin-bottom:16px;max-height:42vh;overflow:auto}
.line{padding:6px 0;border-bottom:1px solid #2a2a2a;font-size:14px}.t{color:#888;font-size:12px;margin-left:8px}
.me{color:#7fc7ff}.them{color:#ffd27f}table{width:100%;font-size:12px;border-collapse:collapse}
td{padding:3px 4px;border-bottom:1px solid #2a2a2a;direction:ltr;text-align:left}
</style></head><body>
<header><h1>שרה</h1><span id="models"></span></header>
<main><div><img src="/stream" alt="camera"></div>
<div><div class="box"><h2>שאלות ותשובות</h2><div id="talk"></div></div>
<div class="box"><h2>קריאות למודלים</h2><table id="calls"></table></div></div></main>
<script>
async function tick(){
  const d = await (await fetch('/data.json')).json();
  document.getElementById('models').innerHTML = d.models.map(m => `<span class="pill">${m}</span>`).join(' ');
  document.getElementById('talk').innerHTML = d.talk.map(x =>
    `<div class="line"><span class="t">${x.time}</span><b class="${x.who=='בן בית'?'them':'me'}">${x.who}:</b> ${x.text}</div>`).join('');
  document.getElementById('calls').innerHTML = d.calls.map(c =>
    `<tr><td>${c.time}</td><td>${c.model}</td><td>$${c.cost}</td></tr>`).join('');
}
tick(); setInterval(tick, 3000);
</script></body></html>"""


def data():
    talk = []
    if os.path.exists(memory.LOG):
        for line in open(memory.LOG):
            if line.strip():
                x = json.loads(line)
                talk.append({"time": time.strftime("%d/%m %H:%M", time.localtime(x["t"])),
                             "who": html.escape(x["who"]), "text": html.escape(x["text"])})
    calls = []
    if os.path.exists(openrouter.CALLS):
        with open(openrouter.CALLS) as f:
            calls = [{"time": r["time"][5:], "model": html.escape(r["model"]), "cost": html.escape(r["cost_usd"] or "0")}
                     for r in csv.DictReader(f)]
    spent = spending.total + openrouter.unbilled
    models = [f"דמות: {config.PROFILE}", f"ראייה: {config.VISION_MODEL}", f"שיחה: {config.TALK_MODEL}",
              f"קול: {config.TTS_MODEL}", f"השם: {config.WAKE_MODEL} (מקומי)",
              f"הוצאה: ${spent:.2f} מתוך ${config.SPEND_LIMIT_USD}"]
    return {"models": [html.escape(m) for m in models], "talk": talk[::-1][:60], "calls": calls[::-1][:40]}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # keep the terminal for her own log

    def send(self, body, kind):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/":
            self.send(PAGE.encode(), "text/html; charset=utf-8")
        elif self.path == "/data.json":
            self.send(json.dumps(data(), ensure_ascii=False).encode(), "application/json")
        elif self.path == "/stream":
            self.send_response(200)
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=f")
            self.end_headers()
            try:
                while True:
                    if frame is not None:
                        ok, jpg = cv2.imencode(".jpg", cv2.resize(frame, None, fx=0.5, fy=0.5))
                        self.wfile.write(b"--f\r\nContent-Type: image/jpeg\r\n\r\n" + jpg.tobytes() + b"\r\n")
                    time.sleep(0.2)
            except (BrokenPipeError, ConnectionResetError):
                pass  # the browser tab closed
        else:
            self.send_error(404)


def start():
    # Local only: the page shows the camera without blurred faces, so it never leaves this Mac
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"Portal: http://127.0.0.1:{PORT}")
    return server


if __name__ == "__main__":
    import urllib.request
    import numpy as np
    PORT = 8799
    frame = np.zeros((40, 60, 3), np.uint8)
    s = start()
    page = urllib.request.urlopen(f"http://127.0.0.1:{PORT}/").read().decode()
    d = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/data.json"))
    first = urllib.request.urlopen(f"http://127.0.0.1:{PORT}/stream").read(200)
    assert "שרה" in page and d["models"] and b"image/jpeg" in first, (d, first[:60])
    s.shutdown()
    print("portal self-check ok")
