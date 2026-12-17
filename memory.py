"""What was said today, so the model can avoid repeating jokes and call back to earlier ones."""
import json
import os
import time
from config import ROOM

LOG = os.path.join(os.path.dirname(__file__), "memory.jsonl")
KEEP_DAYS = 2


def prune():
    # Keep only the last KEEP_DAYS days on disk
    if not os.path.exists(LOG):
        return
    cutoff = time.time() - KEEP_DAYS * 86400
    keep = [line for line in open(LOG) if line.strip() and json.loads(line)["t"] >= cutoff]
    with open(LOG, "w") as f:
        f.writelines(keep)


def add(who, text):
    prune()
    if text:
        with open(LOG, "a") as f:
            f.write(json.dumps({"t": time.time(), "who": who, "text": text}, ensure_ascii=False) + "\n")


def today(n=20):
    # The last n lines from today only (a new day starts fresh)
    if not os.path.exists(LOG):
        return []
    start = time.mktime(time.localtime()[:3] + (0, 0, 0, 0, 0, -1))
    lines = [json.loads(line) for line in open(LOG) if line.strip()]
    return [f"{time.strftime('%H:%M', time.localtime(x['t']))} {x['who']}: {x['text']}" for x in lines if x["t"] >= start][-n:]


def prompt():
    lines = today()
    if not lines:
        return ""
    return (f"מה כבר נאמר היום ב{ROOM}:\n" + "\n".join(lines) +
            "\nאל תחזור על אותה בדיחה או ניסוח. מותר לחזור לבדיחה מקודם כקולבק, אם זה מצחיק.")
