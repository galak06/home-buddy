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
import mic
import phone
import openrouter
import profiles
import shopping
import spending
import voice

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
button,select{background:#2a2a2a;color:#eee;border:1px solid #3a3a3a;border-radius:10px;padding:0 14px;min-height:44px;font:inherit;font-size:14px;cursor:pointer;transition:background .15s,border-color .15s,opacity .15s,transform .08s}
button:hover,select:hover{background:#333}button:active{transform:scale(.97)}button:disabled{opacity:.55;cursor:wait}
button:focus-visible,select:focus-visible,input:focus-visible{outline:2px solid #7fc7ff;outline-offset:2px}
button.primary,button.icon{background:#2f5d8a;border-color:#3d75ab;color:#fff;font-weight:600}button.primary:hover,button.icon:hover{background:#386da1}
button.icon{width:44px;padding:0;font-size:20px}
button.toggle[aria-pressed=true]{background:#3d311a;border-color:#d99a26;color:#ffd27f}
button.toggle.sleep[aria-pressed=true]{background:#27223d;border-color:#8b78d6;color:#d5caff}
.say{padding-top:10px;border-top:1px solid #2a2a2a}
.toast{position:fixed;bottom:18px;left:50%;transform:translateX(-50%) translateY(12px);background:#222;border:1px solid #4caf50;color:#fff;padding:8px 16px;border-radius:999px;font-size:13px;opacity:0;pointer-events:none;transition:opacity .2s,transform .2s;z-index:10}
.toast.show{opacity:1;transform:translateX(-50%) translateY(0)}
button.x{background:none;border:0;color:#f88;min-height:36px;min-width:36px;padding:0 6px}.state{font-size:18px;font-weight:600;margin-bottom:10px;min-height:24px}
.controls{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:12px}
input{background:#222;color:#eee;border:1px solid #3a3a3a;border-radius:10px;padding:0 12px;min-height:44px;font:inherit;font-size:14px;flex:1;min-width:0}
form{display:flex;gap:8px;margin-top:8px}
.mic{display:inline-flex;gap:8px;align-items:center}#micText{display:inline-block;min-width:150px}
button.toggle{min-width:110px}
summary{cursor:pointer;display:flex;gap:10px;align-items:baseline;list-style:none}summary::before{content:'◀';font-size:11px;color:#888}details[open] summary::before{content:'▼'}
summary h2{display:inline;margin:0}#callsSum{color:#aaa;font-size:13px}.meter{width:90px;height:8px;background:#333;border-radius:4px;overflow:hidden}
.meter i{display:block;height:100%;width:0;background:#4caf50;transition:width .15s}
.bars{display:flex;gap:6px;align-items:flex-end;height:90px}.bar{flex:1;text-align:center;font-size:11px;color:#aaa}
.bar div{background:#2f5d8a;border-radius:4px 4px 0 0;margin-bottom:4px}
@media (max-width:800px){main{grid-template-columns:1fr}.box{max-height:none}}
</style></head><body>
<header><h1>שרה</h1><span class="pill" id="room"></span><span class="pill" id="phone" title="מה אפליקציית הטלפון תומכת בו"></span><span class="pill mic" id="mic"><span id="micText">🎤</span><span class="meter"><i id="micBar"></i></span></span><span id="models"></span></header>
<main><div><img id="cam" alt="camera">
<div class="box"><div class="state" id="state"></div><div class="controls" role="group" aria-label="מצב ודמות">
<button type="button" class="toggle sleep" id="sleepBtn" aria-pressed="false" onclick="post(this.dataset.on ? '/wake' : '/sleep', this, this.dataset.on ? 'התעוררה' : 'הלכה לישון')">לישון</button>
<button type="button" class="toggle" id="quiet" aria-pressed="false" onclick="post(this.dataset.on ? '/quiet?minutes=0' : '/quiet?minutes=60', this, this.dataset.on ? 'השקט בוטל' : 'שקט לשעה')">שקט לשעה</button>
<select id="profile" aria-label="דמות" onchange="post('/profile?name='+encodeURIComponent(this.value), this, 'הדמות עודכנה')"></select></div>
<div id="timers"></div>
<form class="say" onsubmit="send('/say', 'text', this, 'נשלח'); return false"><input name="v" aria-label="טקסט שהיא תגיד" placeholder="להגיד משהו בקול..."><button class="primary">תגידי</button></form></div>
<div class="box"><h2>הוצאה ב-7 הימים האחרונים</h2><div class="bars" id="spend"></div></div></div>
<div><div class="box"><h2>רשימת קניות</h2><div id="shopping"></div>
<form onsubmit="send('/shopping/add', 'item', this, 'נוסף לרשימה'); return false"><input name="v" aria-label="פריט לרשימה" placeholder="להוסיף לרשימה..."><button class="icon" aria-label="להוסיף">+</button></form></div>
<div class="box"><h2>שאלות ותשובות</h2><div id="talk"></div></div>
<details class="box" id="callsBox"><summary><h2>קריאות למודלים</h2><span id="callsSum"></span></summary><table id="calls"></table></details></div></main>
<script>
let toastTimer;
function toast(msg){ const t = document.getElementById('toast'); t.textContent = msg; t.style.borderColor = msg.startsWith('⚠') ? '#e53935' : '#4caf50';
  t.classList.add('show'); clearTimeout(toastTimer); toastTimer = setTimeout(() => t.classList.remove('show'), 1400); }
async function post(url, el, msg){
  if (el) el.disabled = true;  // no double clicks while the request is on its way
  try { const r = await fetch(url, {method:'POST'}); if (msg) toast(r.ok ? '✓ ' + msg : '⚠ לא הצליח'); }
  catch (e) { toast('⚠ אין חיבור לשרה'); }
  finally { if (el) el.disabled = false; }
  tick(); }
function send(path, key, form, msg){ const v = form.v.value.trim(); if (!v) return; form.v.value = '';
  post(path + '?' + key + '=' + encodeURIComponent(v), form.querySelector('button'), msg); }
async function tick(){
  const d = await (await fetch('/data.json')).json();
  const $ = id => document.getElementById(id);
  $('models').innerHTML = d.models.map(m => `<span class="pill">${m}</span>`).join(' ');
  $('state').textContent = d.state;
  const toggle = (id, on, onText, offText) => { const b = $(id); b.dataset.on = on ? '1' : '';
    b.setAttribute('aria-pressed', on ? 'true' : 'false'); b.textContent = on ? onText : offText; };
  toggle('sleepBtn', d.asleep, '😴 להעיר', 'לישון');
  toggle('quiet', d.quiet, '🔕 לבטל שקט', 'שקט לשעה');
  // the phone app's abilities: an older app or a phone without a sensor shows ✗, and the Mac does not use it
  const ph = d.phone, has = k => ph.caps.includes(k) ? '✓' : '✗';
  $('phone').textContent = !ph.caps.length ? '📱 הטלפון לא מחובר'
    : `📱 רמקול ${has('speaker')} · מסך ${has('screen')} · אור ${(ph.caps.includes('light') || ph.caps.includes('webcam_light')) && ph.lux >= 0 ? Math.round(ph.lux) + ' lux' : has('light')}`
      + ` · תנועה ${ph.caps.includes('motion') ? '✓' : '✗ (המק מזהה בעצמו)'}`;
  $('room').textContent = '📍 ' + d.room;
  const sel = $('profile');
  if (document.activeElement !== sel)
    sel.innerHTML = d.profiles.map(p => `<option ${p==d.profile?'selected':''}>${p}</option>`).join('');
  $('timers').innerHTML = d.timers.map(t => `<div class="line">⏱ ${t.label}: עוד ${t.left}</div>`).join('');
  $('shopping').innerHTML = d.shopping.length ? d.shopping.map(i =>
    `<div class="line">${i}<button class="x" onclick="post('/shopping/remove?item='+encodeURIComponent('${i}'))">✕</button></div>`).join('')
    : '<div class="t">ריקה</div>';
  $('talk').innerHTML = d.talk.map(x =>
    `<div class="line"><span class="t">${x.time}</span><b class="${x.who=='בן בית'?'them':'me'}">${x.who}:</b> ${x.text}</div>`).join('');
  const top = Math.max(...d.spend.map(s => s.usd), 0.01);
  $('spend').innerHTML = d.spend.map(s => `<div class="bar"><div style="height:${Math.round(60 * s.usd / top) + 2}px"></div>$${s.usd.toFixed(2)}<br>${s.day}</div>`).join('');
  $('calls').innerHTML = d.calls.map(c => `<tr><td>${c.time}</td><td>${c.model}</td><td>$${c.cost}</td></tr>`).join('');
  $('callsSum').textContent = d.calls.length + ' קריאות אחרונות, $' + d.calls.reduce((a, c) => a + Number(c.cost), 0).toFixed(4);
}
tick(); setInterval(tick, 2000);
// the mic meter: its own fast poll, so the bar moves with the voice
const MIC = {listening: ['🎤 מקשיבה', '#4caf50'], recording: ['🔴 מקליטה תשובה', '#e53935'], talking: ['🔈 מדברת', '#888'], off: ['🎤 המיקרופון מנותק', '#555']};
async function micTick(){
  try {
    const m = await (await fetch('/mic.json')).json();
    const [label, color] = MIC[m.state];
    document.getElementById('micText').textContent = label;
    const bar = document.getElementById('micBar');
    bar.style.background = color;
    bar.style.width = Math.max(0, Math.min(100, Math.round((Math.log10(m.level + 1) - 1) / 2.3 * 100))) + '%';  // log: room noise ~15%, speech 50-90%
  } catch (e) {}
  setTimeout(micTick, 200);
}
micTick();
// one still at a time instead of an MJPEG stream: some browsers freeze a long stream, this keeps going after restarts too
const cam = document.getElementById('cam');
function next(){ const n = new Image(); n.onload = () => { cam.src = n.src; setTimeout(next, 250); };
  n.onerror = () => setTimeout(next, 2000); n.src = '/frame.jpg?' + Date.now(); }
next();
</script><div id="toast" class="toast" role="status" aria-live="polite"></div></body></html>"""


def state():
    s = status()
    mood = "😴 ישנה" if conversation.asleep.is_set() else "🗣 מדברת" if s["talking"] else "👂 מקשיבה"
    if conversation.quiet_until > time.time():
        mood += f" · שקט עד {time.strftime('%H:%M', time.localtime(conversation.quiet_until))}"
    elif s.get("night"):
        mood += " · שעות לילה (עונה רק לשם)"
    return f"{mood} · אנשים במצלמה: {s['people']}"


def data():
    talk = []
    if os.path.exists(memory.LOG):
        for line in open(memory.LOG):
            if line.strip():
                x = json.loads(line)
                talk.append({"time": time.strftime("%d/%m %H:%M", time.localtime(x["t"])),
                             "who": html.escape(x["who"]), "text": html.escape(x["text"])})
    calls, per_day = [], {}
    if os.path.exists(openrouter.CALLS):
        with open(openrouter.CALLS) as f:
            for r in csv.DictReader(f):
                calls.append({"time": r["time"][5:], "model": html.escape(r["model"]), "cost": html.escape(r["cost_usd"] or "0")})
                per_day[r["time"][:10]] = per_day.get(r["time"][:10], 0.0) + float(r["cost_usd"] or 0)
    days = [time.strftime("%Y-%m-%d", time.localtime(time.time() - i * 86400)) for i in range(6, -1, -1)]
    spend = [{"day": d[8:10] + "/" + d[5:7], "usd": round(per_day.get(d, 0.0), 4)} for d in days]
    now = time.time()
    conversation.timers[:] = [t for t in conversation.timers if t[0] > now]
    timers = [{"label": html.escape(label or "טיימר"), "left": f"{int(end - now) // 60}:{int(end - now) % 60:02d}"}
              for end, label in conversation.timers]
    spent = spending.total + openrouter.unbilled
    models = [f"ראייה: {config.VISION_MODEL}", f"שיחה: {config.TALK_MODEL}", f"קול: {config.TTS_MODEL}",
              f"השם: {config.WAKE_MODEL} (מקומי)", f"הוצאה: ${spent:.2f} מתוך ${config.SPEND_LIMIT_USD}"]
    return {"models": [html.escape(m) for m in models], "state": state(), "profile": config.PROFILE,
            "profiles": list(profiles.PROFILES), "timers": timers, "room": config.ROOM, "phone": {"on": config.PHONE_SPEAKER, "caps": sorted(phone.caps), "lux": phone.lux}, "quiet": conversation.quiet_until > time.time(), "asleep": conversation.asleep.is_set(),
            "shopping": [html.escape(i).replace("'", "&#39;") for i in shopping.items()],
            "talk": talk[::-1][:60], "calls": calls[::-1][:40], "spend": spend}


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
        elif url.path == "/shopping/add" and q.get("item"):
            shopping.add([q["item"][0].strip()[:60]])
        elif url.path == "/quiet" and q.get("minutes", [""])[0].isdigit():
            conversation.quiet_until = time.time() + int(q["minutes"][0]) * 60
            conversation.ignored = 0  # minutes=0 cancels: a fresh start, also for the "ignored twice" pause
            print(f"portal: quiet for {q['minutes'][0]} min")
        elif url.path == "/say" and q.get("text"):
            text = q["text"][0].strip()[:200]
            memory.add("עוזר", text)
            threading.Thread(target=voice.speak, args=(text,), daemon=True).start()
        else:
            return self.send_error(404)
        self.send(b"ok", "text/plain")

    def do_GET(self):
        if self.path == "/":
            self.send(PAGE.encode(), "text/html; charset=utf-8")
        elif self.path == "/mic.json":
            live = time.time() - mic.last["time"] < 2
            state = "off" if not live else "talking" if status()["talking"] and not conversation.listening.is_set() \
                else "recording" if conversation.listening.is_set() else "listening"
            self.send(json.dumps({"state": state, "level": mic.last["level"] if live else 0}).encode(), "application/json")
        elif self.path == "/data.json":
            self.send(json.dumps(data(), ensure_ascii=False).encode(), "application/json")
        elif self.path.split("?")[0] == "/frame.jpg":
            if frame is None:
                return self.send_error(503)
            ok, jpg = cv2.imencode(".jpg", cv2.resize(frame, None, fx=0.5, fy=0.5), [cv2.IMWRITE_JPEG_QUALITY, 75])
            self.send(jpg.tobytes(), "image/jpeg")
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
    assert json.load(urllib.request.urlopen(base + "/data.json"))["room"] == config.ROOM
    assert json.load(urllib.request.urlopen(base + "/mic.json"))["state"] == "off"
    post("/wake"); assert "מקשיבה" in json.load(urllib.request.urlopen(base + "/data.json"))["state"]
    post("/profile?name=natural"); assert config.PROFILE == "natural"
    post("/quiet?minutes=60"); assert "שקט עד" in json.load(urllib.request.urlopen(base + "/data.json"))["state"]
    post("/quiet?minutes=0")
    shopping.FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".shopping_selfcheck.txt"); shopping.clear()
    post("/shopping/add?item=" + urllib.parse.quote("חלב")); assert shopping.items() == ["חלב"]; shopping.clear()
    assert len(json.load(urllib.request.urlopen(base + "/data.json"))["spend"]) == 7
    assert urllib.request.urlopen(base + "/frame.jpg?1").read(3) == b"\xff\xd8\xff"
    s.shutdown()
    print("portal self-check ok")
