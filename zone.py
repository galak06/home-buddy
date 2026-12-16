"""One watched zone: who is in it, how long, and whether it may fire now."""
import cv2

import config

EMPTY_GRACE_SECONDS = 2  # one missed detection doesn't restart the dwell timer


def inside(point, box):
    x, y = point
    x1, y1, x2, y2 = box
    return x1 <= x <= x2 and y1 <= y <= y2


class Zone:
    def __init__(self, cfg):
        self.cfg = cfg
        self.entered = None      # when the current visit started
        self.last_seen = None
        self.fired = False       # already fired during this visit
        self.checking = False    # a model check is running
        self.last_spoken = 0.0
        self.next_check = 0.0    # the model said "not really doing it": wait before asking again

    def __getitem__(self, key):  # zone["activity"], zone["box"]... read the config entry
        return self.cfg[key]

    def get(self, key, default=None):
        return self.cfg.get(key, default)

    @property
    def detect(self):  # COCO class names this zone watches
        return self.cfg.get("detect", ["person"])

    def occupied(self, found):
        """found: (kind, foot point, box) per detection."""
        return any(kind in self.detect and inside(foot, self["box"]) for kind, foot, _ in found)

    def update(self, occupied, now):
        """True when the zone should fire now: someone stayed `dwell` seconds, not cooling down, not busy."""
        if not occupied:
            if self.last_seen is not None and now - self.last_seen > EMPTY_GRACE_SECONDS:
                self.entered = self.last_seen = None
                self.fired = False
            return False
        if self.entered is None:
            self.entered = now
        self.last_seen = now
        if self.fired or now - self.entered < self["dwell"]:
            return False
        cooling = now - self.last_spoken < self.get("cooldown", config.COOLDOWN_SECONDS) or now < self.next_check
        if self.checking or cooling:
            return False  # still here: fire once the check or the cooldown is over
        self.fired = True
        return True

    def spoke(self, now):
        self.last_spoken = now

    def retry_later(self, now):
        # Not the real activity yet: a fresh visit, looked at again after RECHECK_SECONDS
        self.fired = False
        self.entered = now
        self.next_check = now + config.RECHECK_SECONDS

    def draw(self, view, now):
        # Green while someone is in the zone, with seconds waited so far
        color = (0, 200, 0) if self.entered is not None else (0, 0, 255)
        x1, y1, x2, y2 = self["box"]
        cv2.rectangle(view, (x1, y1), (x2, y2), color, 4)
        label = self["name"]
        if self.entered is not None:
            label += f" {min(now - self.entered, self['dwell']):.0f}/{self['dwell']}s"
        cv2.putText(view, label, (x1, max(y1 - 12, 30)), cv2.FONT_HERSHEY_SIMPLEX, 1.4, color, 3)


if __name__ == "__main__":
    T = 1000  # clock far from 0, like time.time()
    z = Zone({"name": "t", "box": (0, 0, 1, 1), "dwell": 2, "cooldown": 10})
    fired = [t for t in range(T, T + 40) if z.update(True, t) and (z.spoke(t) or True)]
    assert fired == [T + 2], fired                 # stays: fires once per visit
    z.update(False, T + 41); z.update(False, T + 44)   # leaves
    fired = [t for t in range(T + 45, T + 60) if z.update(True, t)]
    assert fired == [T + 47], fired                # comes back: a new visit
    z = Zone({"name": "t", "box": (0, 0, 1, 1), "dwell": 2})
    config.RECHECK_SECONDS = 20
    fired = []
    for t in range(T, T + 50):
        if z.update(True, t):
            fired.append(t); z.retry_later(t)      # model: "not doing anything"
    assert fired == [T + 2, T + 22, T + 42], fired
    z = Zone({"name": "t", "box": (0, 0, 1, 1), "dwell": 2, "cooldown": 10}); z.spoke(T)
    assert [t for t in range(T, T + 15) if z.update(True, t)] == [T + 10]  # lingering through a cooldown fires after it
    z = Zone({"name": "t", "box": (0, 0, 10, 10), "detect": ["dog"]})
    assert z.occupied([("dog", (5, 5), None)]) and not z.occupied([("person", (5, 5), None), ("dog", (50, 5), None)])
    print("zone self-check ok")
