"""A small web page on the Mac: the live camera, her state and controls, the models, and what was said (http://127.0.0.1:8765)."""
import csv
import html
import json
import os
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2

import config
import conversation
import memory
import openrouter
import profiles
import shopping
import spending

frame = None  # the annotated camera view; main.py sets it every frame
status = lambda: {"talking": False, "people": 0}  # main.py replaces it with the live values
PORT = 8765

PAGE = """<!doctype html><html lang="he" dir="rtl"><head><meta charset="utf-8"><title>שרה</title>
<style>
body{font-family:-apple-system,system-ui,sans-serif;margin:0;background:#111;color:#eee}
header{padding:12px 20px;background:#1b1b1b;display:flex;gap:12px;align-items:center;flex-wrap:wrap}
h1{font-size:20px;margin:0 0 0 12px}.pill{background:#2a2a2a;border-radius:12px;padding:4px 10px;font-size:13px}
main{display:grid;grid-template-columns:minmax(0,3fr) minmax(320px,2fr);gap:16px;padding:16px}
img{width:100%;border-radius:8px;background:#000}h2{font-size:15px;margin:0 0 8px}
.box{background:#1b1b1b;border-radius:8px;padding:12px;margin-bottom:16px;max-height:36vh;overflow:auto}
.line{padding:6px 0;border-bottom:1px solid #2a2a2a;font-size:14px}.t{color:#888;font-size:12px;margin-left:8px}
.me{color:#7fc7ff}.them{color:#ffd27f}table{width:100%;font-size:12px;border-collapse:collapse}
td{padding:3px 4px;border-bottom:1px solid #2a2a2a;direction:ltr;text-align:left}
button,select{background:#2f5d8a;color:#fff;border:0;border-radius:8px;padding:8px 14px;font-size:14px;cursor:pointer}
button.x{background:none;color:#f88;padding:0 8px}.state{font-size:18px;font-weight:600}
.controls{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:12px}
</style></head><body>
<header><h1>שרה</h1><span id="models"></span></header>
<main><div><img id="cam" alt="camera">
<div class="box"><div class="controls"><span class="state" id="state"></span>
<button onclick="post('/sleep')">לישון</button><button onclick="post('/wake')">להעיר</button>
<select id="profile" onchange="post('/profile?name='+this.value)"></select></div>
<div id="timers"></div></div></div>
<div><div class="box"><h2>רשימת קניות</h2><div id="shopping"></div></div>
<div class="box"><h2>שאלות ותשובות</h2><div id="talk"></div></div>
<div class="box"><h2>קריאות למודלים</h2><table id="calls"></table></div></div></main>
<script>
async function post(url){ await fetch(url, {method:'POST'}); tick(); }
async function tick(){
  const d = await (await fetch('/data.json')).json();
  const $ = id => document.getElementById(id);
  $('models').innerHTML = d.models.map(m => `<span class="pill">${m}</span>`).join(' ');
  $('state').textContent = d.state;
  const sel = $('profile');
  if (document.activeElement !== sel)
    sel.innerHTML = d.profiles.map(p => `<option ${p==d.profile?'selected':''}>${p}</option>`).join('');
  $('timers').innerHTML = d.timers.map(t => `<div class="line">⏱ ${t.label}: עוד ${t.left}</div>`).join('');
  $('shopping').innerHTML = d.shopping.length ? d.shopping.map(i =>
    `<div class="line">${i}<button class="x" onclick="post('/shopping/remove?item='+encodeURIComponent('${i}'))">✕</button></div>`).join('')
    : '<div class="t">ריקה</div>';
  $('talk').innerHTML = d.talk.map(x =>
    `<div class="line"><span class="t">${x.time}</span><b class="${x.who=='בן בית'?'them':'me'}">${x.who}:</b> ${x.text}</div>`).join('');
  $('calls').innerHTML = d.calls.map(c => `<tr><td>${c.time}</td><td>${c.model}</td><td>$${c.cost}</td></tr>`).join('');
}
tick(); setInterval(tick, 2000);
// one still at a time instead of an MJPEG stream: some browsers freeze a long stream, this keeps going after restarts too
const cam = document.getElementById('cam');
function next(){ const n = new Image(); n.onload = () => { cam.src = n.src; setTimeout(next, 250); };
  n.onerror = () => setTimeout(next, 2000); n.src = '/frame.jpg?' + Date.now(); }
next();
</script></body></html>"""


def state():
    s = status()
    mood = "😴 ישנה" if conversation.asleep.is_set() else "🗣 מדברת" if s["talking"] else "👂 מקשיבה"
    return f"{mood} · אנשים במצלמה: {s['people']}"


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
    now = time.time()
    conversation.timers[:] = [t for t in conversation.timers if t[0] > now]
    timers = [{"label": html.escape(label or "טיימר"), "left": f"{int(end - now) // 60}:{int(end - now) % 60:02d}"}
              for end, label in conversation.timers]
    spent = spending.total + openrouter.unbilled
    models = [f"ראייה: {config.VISION_MODEL}", f"שיחה: {config.TALK_MODEL}", f"קול: {config.TTS_MODEL}",
              f"השם: {config.WAKE_MODEL} (מקומי)", f"הוצאה: ${spent:.2f} מתוך ${config.SPEND_LIMIT_USD}"]
    return {"models": [html.escape(m) for m in models], "state": state(), "profile": config.PROFILE,
            "profiles": list(profiles.PROFILES), "timers": timers,
            "shopping": [html.escape(i).replace("'", "&#39;") for i in shopping.items()],
            "talk": talk[::-1][:60], "calls": calls[::-1][:40]}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # keep the terminal for her own log

    def send(self, body, kind):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        url = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(url.query)
        if url.path == "/sleep":
            conversation.asleep.set()
            print("portal: asleep")
        elif url.path == "/wake":
            conversation.asleep.clear()
            print("portal: awake")
        elif url.path == "/profile" and q.get("name", [""])[0] in profiles.PROFILES:
            config.PROFILE = q["name"][0]  # read on every call, so the next line is already in the new voice
            print(f"portal: profile {config.PROFILE}")
        elif url.path == "/shopping/remove" and q.get("item"):
            shopping.remove(q["item"][0])
        else:
            return self.send_error(404)
        self.send(b"ok", "text/plain")

    def do_GET(self):
        if self.path == "/":
            self.send(PAGE.encode(), "text/html; charset=utf-8")
        elif self.path == "/data.json":
            self.send(json.dumps(data(), ensure_ascii=False).encode(), "application/json")
        elif self.path.split("?")[0] == "/frame.jpg":
            if frame is None:
                return self.send_error(503)
            ok, jpg = cv2.imencode(".jpg", cv2.resize(frame, None, fx=0.5, fy=0.5), [cv2.IMWRITE_JPEG_QUALITY, 75])
            self.send(jpg.tobytes(), "image/jpeg")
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
    # Local only: the page shows the camera without blurred faces and has controls, so it never leaves this Mac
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
    base = f"http://127.0.0.1:{PORT}"
    post = lambda path: urllib.request.urlopen(urllib.request.Request(base + path, method="POST")).read()
    assert "שרה" in urllib.request.urlopen(base + "/").read().decode()
    post("/sleep"); assert "ישנה" in json.load(urllib.request.urlopen(base + "/data.json"))["state"]
    post("/wake"); assert "מקשיבה" in json.load(urllib.request.urlopen(base + "/data.json"))["state"]
    post("/profile?name=savta"); assert config.PROFILE == "savta"
    assert b"image/jpeg" in urllib.request.urlopen(base + "/stream").read(200)
    assert urllib.request.urlopen(base + "/frame.jpg?1").read(3) == b"\xff\xd8\xff"
    s.shutdown()
    print("portal self-check ok")
