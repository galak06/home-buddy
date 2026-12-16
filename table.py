"""Notice someone getting up from the table after a meal, so she can check for dishes left behind."""
import config
from zone import inside

GAP = 10.0  # seconds a seated person may be missed before the sitting counts as over


class Table:
    def __init__(self, box=None):
        self.box = box or config.TABLE_BOX
        self.sat_since = None   # start of the current stay at the table
        self.last_seen = 0.0
        self.meal = False       # someone stayed long enough to have eaten

    def update(self, feet, now):
        """feet: (x, y) foot points of people. True once, `away` seconds after a meal ends."""
        if any(inside(foot, self.box) for foot in feet):
            if self.sat_since is None or now - self.last_seen > GAP:
                self.sat_since = now
            self.last_seen = now
            if now - self.sat_since >= config.TABLE["stay"]:
                self.meal = True
            return False
        if self.meal and now - self.last_seen >= config.TABLE["away"]:
            self.meal, self.sat_since = False, None
            return True
        return False


if __name__ == "__main__":
    t, T, seat = Table((0, 0, 100, 100)), 1000, [(50, 50)]
    assert not any(t.update(seat, T + s) for s in range(0, 30))           # short visit: no meal
    assert not any(t.update([], T + 30 + s) for s in range(0, 60))         # ...so nothing fires
    stay, away = config.TABLE["stay"], config.TABLE["away"]
    assert not any(t.update(seat, T + 100 + s) for s in range(0, stay + 1))
    fired = [s for s in range(0, away + 30) if t.update([], T + 100 + stay + s)]
    assert fired == [away], fired                                          # once, `away` s after leaving
    print("table self-check ok")
