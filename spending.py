import csv
import json
import os
import sys
import time
import urllib.request

import config
import openrouter

LOG = os.path.join(os.path.dirname(__file__), "spending.csv")
total = 0.0  # latest known spend, refreshed by watch()


def over_limit():
    # The balance is checked every 15 min; calls since then count right away
    return total + openrouter.unbilled >= config.SPEND_LIMIT_USD


def record():
    # Total spend of the kitchen key, straight from OpenRouter (all models, all calls)
    req = openrouter.request(url="https://openrouter.ai/api/v1/key")
    data = json.load(urllib.request.urlopen(req, timeout=15))["data"]
    new = not os.path.exists(LOG)
    with open(LOG, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["time", "total_usd", "limit_remaining_usd"])
        w.writerow([time.strftime("%Y-%m-%d %H:%M"), data["usage"], data.get("limit_remaining")])
    return data["usage"]


def watch(every_seconds=900):
    global total
    while True:
        try:
            before = openrouter.unbilled
            total = record()
            openrouter.unbilled -= before  # calls that ended during the check stay counted
            if over_limit():
                print(f"Spending limit reached (${total:.2f} of ${config.SPEND_LIMIT_USD}): paid models are off")
        except Exception as e:
            print(f"spending log failed ({e})")
        time.sleep(every_seconds)


def report():
    rows = []
    if os.path.exists(LOG):
        with open(LOG) as f:
            rows = list(csv.DictReader(f))
    last_per_day = {}
    for r in rows:
        last_per_day[r["time"][:10]] = float(r["total_usd"])
    prev = 0.0
    for day, total in last_per_day.items():
        print(f"{day}  ${total - prev:.4f}")
        prev = total
    if rows and rows[-1].get("limit_remaining_usd"):
        print(f"total       ${prev:.4f}  (remaining ${float(rows[-1]['limit_remaining_usd']):.2f})")
    else:
        print(f"total       ${prev:.4f}")
    if os.path.exists(openrouter.CALLS):
        per_model = {}
        with open(openrouter.CALLS) as f:
            for r in csv.DictReader(f):
                n, usd = per_model.get(r["model"], (0, 0.0))
                per_model[r["model"]] = (n + 1, usd + float(r["cost_usd"] or 0))
        print("\nper model (from calls.csv):")
        for model, (n, usd) in sorted(per_model.items(), key=lambda x: -x[1][1]):
            print(f"  {model:32} {n:5} calls  ${usd:.4f}")


if __name__ == "__main__":
    if "--now" in sys.argv:
        record()
    report()
