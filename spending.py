import csv
import json
import os
import sys
import time
import urllib.request

import config
from vision import KEY

LOG = os.path.join(os.path.dirname(__file__), "spending.csv")
total = 0.0  # latest known spend, refreshed by watch()


def over_limit():
    return total >= config.SPEND_LIMIT_USD


def record():
    # Total spend of the kitchen key, straight from OpenRouter (all models, all calls)
    req = urllib.request.Request("https://openrouter.ai/api/v1/key", headers={"Authorization": f"Bearer {KEY}"})
    data = json.load(urllib.request.urlopen(req, timeout=15))["data"]
    new = not os.path.exists(LOG)
    with open(LOG, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["time", "total_usd", "limit_remaining_usd"])
        w.writerow([time.strftime("%Y-%m-%d %H:%M"), data["usage"], data.get("limit_remaining")])
    return data["usage"]


def watch(every_seconds=900):
    while True:
        global total
        try:
            total = record()
            if over_limit():
                print(f"Spending limit reached (${total:.2f} of ${config.SPEND_LIMIT_USD}): paid models are off")
        except Exception as e:
            print(f"spending log failed ({e})")
        time.sleep(every_seconds)


def report():
    with open(LOG) as f:
        rows = list(csv.DictReader(f))
    last_per_day = {}
    for r in rows:
        last_per_day[r["time"][:10]] = float(r["total_usd"])
    prev = 0.0
    for day, total in last_per_day.items():
        print(f"{day}  ${total - prev:.4f}")
        prev = total
    print(f"total       ${prev:.4f}  (remaining ${float(rows[-1]['limit_remaining_usd']):.2f})")


if __name__ == "__main__":
    if "--now" in sys.argv:
        record()
    report()
