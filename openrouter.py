import csv
import json
import os
import time
import urllib.request

URL = "https://openrouter.ai/api/v1/chat/completions"


def load_key():
    key = os.environ.get("HOME_BUDDY_OPENROUTER_KEY")
    if key:
        return key
    path = os.path.join(os.path.dirname(__file__), ".env")
    if os.path.exists(path):
        with open(path) as f:
            for line in f:
                if line.startswith("HOME_BUDDY_OPENROUTER_KEY="):
                    return line.split("=", 1)[1].strip().strip('"')
    raise SystemExit("HOME_BUDDY_OPENROUTER_KEY missing from .env")


KEY = load_key()
CALLS = os.path.join(os.path.dirname(__file__), "calls.csv")


unbilled = 0.0  # cost of calls since the last balance check (spending.py adds it to the total)


def log_call(model, usage):
    # One row per model call, so you can see exactly what costs money
    global unbilled
    if not usage:
        return
    unbilled += float(usage.get("cost") or 0)
    new = not os.path.exists(CALLS)
    with open(CALLS, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["time", "model", "prompt_tokens", "completion_tokens", "cost_usd"])
        w.writerow([time.strftime("%Y-%m-%d %H:%M:%S"), model, usage.get("prompt_tokens"),
                    usage.get("completion_tokens"), usage.get("cost")])


def request(body=None, url=URL):
    if body is not None:
        # Kitchen pictures and voices: only providers that keep nothing and never train on it (a body may relax this)
        body = {"provider": {"zdr": True, "data_collection": "deny"}, **body}
    data = None if body is None else json.dumps(body).encode()
    return urllib.request.Request(url, data=data, headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"})


def chat_json(body, timeout=20):
    # One chat call whose answer is a JSON object
    with urllib.request.urlopen(request(body), timeout=timeout) as resp:
        data = json.load(resp)
    log_call(body.get("model"), data.get("usage"))
    text = data["choices"][0]["message"]["content"] or "{}"
    # Models sometimes wrap JSON in ```json fences
    text = text.strip().removeprefix("```json").removeprefix("```").removesuffix("```")
    return json.loads(text)
