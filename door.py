"""Tell entering from leaving at the brown door, from where people appear and disappear."""
import config

GRACE = 1.0   # seconds a person may be missed in the door before it counts as empty
RECENT = 1.5  # seconds: "was just near the door inside the kitchen"


class Door:
    def __init__(self, box=None):
        self.box = box or config.DOOR_BOX
        self.came_from = None   # "inside" or "outside" while someone is in the door
        self.last_in_door = 0.0
        self.last_near = -99.0

    def near(self, x, y):
        # Kitchen floor right next to the door (left of it, same height band)
        x1, y1, x2, y2 = self.box
        return x1 - config.DOOR_NEAR <= x < x1 and y >= y1

    def update(self, feet, now):
        """feet: (x, y) foot points of people. Returns "in", "out" or None."""
        x1, y1, x2, y2 = self.box
        in_door = any(x1 <= x <= x2 and y1 <= y <= y2 for x, y in feet)
        if any(self.near(x, y) for x, y in feet):
            self.last_near = now
        if in_door:
            if self.came_from is None:
                self.came_from = "inside" if now - self.last_near < RECENT else "outside"
            self.last_in_door = now
            return None
        if self.came_from is None or now - self.last_in_door < GRACE:
            return None
        went = "inside" if self.last_near > self.last_in_door else "outside"  # seen on the kitchen side after the door
        came, self.came_from = self.came_from, None
        if came == "outside" and went == "inside":
            return "in"
        if came == "inside" and went == "outside":
            return "out"
        return None


if __name__ == "__main__":
    # Self-check with a fake door at x 1600-1920 and frames 0.2 s apart
    config.DOOR_NEAR = 400
    def run(path):
        d, events = Door((1600, 400, 1920, 1080)), []
        for i, feet in enumerate(path):
            e = d.update(feet, i * 0.2)
            if e:
                events.append(e)
        return events
    door, room, gone = [[(1750, 1000)]], [[(1400, 1000)]], [[]]
    assert run(gone * 5 + door * 5 + room * 15) == ["in"], run(gone * 5 + door * 5 + room * 15)
    assert run(room * 5 + door * 5 + gone * 15) == ["out"]
    assert run(gone * 5 + door * 3 + gone * 15) == []          # someone just peeks in
    assert run(room * 5 + door * 3 + room * 15) == []          # walks to the door and back
    assert run(gone * 5 + door * 2 + gone * 2 + door * 2 + room * 15) == ["in"]  # brief missed detection
    print("door self-check ok")
