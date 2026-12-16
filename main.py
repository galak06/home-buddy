import os
import subprocess
import sys
import threading
import time

import cv2
from rfdetr import RFDETRBase
from rfdetr.assets.coco_classes import COCO_CLASSES

import config
import profiles
import spending
import conversation
import door
import vision
import voice

# A zone counts as empty only after no one was seen in it for this long,
# so one missed detection doesn't restart the dwell timer.
EMPTY_GRACE_SECONDS = 2
# No new frame for this long = the phone dropped: show No signal and stop detecting
STALE_SECONDS = 3

CLASS_NAMES = dict(COCO_CLASSES)


def inside(point, box):
    x, y = point
    x1, y1, x2, y2 = box
    return x1 <= x <= x2 and y1 <= y <= y2


def update_zone(state, occupied, now, dwell):
    # Returns True exactly once per visit, when the person has stayed `dwell` seconds.
    if occupied:
        if state["entered"] is None:
            state["entered"] = now
        state["last_seen"] = now
        if not state["spoken"] and now - state["entered"] >= dwell:
            state["spoken"] = True
            return True
    elif state["last_seen"] is not None and now - state["last_seen"] > EMPTY_GRACE_SECONDS:
        state["entered"] = None
        state["last_seen"] = None
        state["spoken"] = False
    return False


def new_state():
    return {"entered": None, "last_seen": None, "spoken": False, "checking": False, "last_spoken": 0, "next_check": 0}


def speak_free(phrase):
    subprocess.Popen(["say", "-v", config.VOICE, phrase])


def speak(phrase):
    threading.Thread(target=voice.speak, args=(phrase,), daemon=True).start()


def play(zone):
    # Sound zones skip the model: play the file, or say the fallback until the file exists
    path = os.path.join(os.path.dirname(__file__), zone["sound"])
    if os.path.exists(path):
        subprocess.Popen(["afplay", path])
    else:
        speak_free(zone["phrase"])


latest = None
latest_time = 0.0
talking = threading.Lock()
people = 0  # people the camera sees right now
person_boxes = []  # their boxes, so their heads can be blurred before upload


def read_stream():
    # Keep only the newest frame: the model is slower than the camera, and
    # reading frames in order would fall further and further behind.
    global latest, latest_time
    cap = cv2.VideoCapture(config.CAMERA_URL)
    while True:
        ok, frame = cap.read()
        if ok:
            latest = frame
            latest_time = time.time()
        else:
            print("Stream lost, reconnecting...")
            cap.release()
            time.sleep(2)
            cap = cv2.VideoCapture(config.CAMERA_URL)


def check_and_speak(zone, state):
    # Runs in a thread: a few frames ~0.5 s apart, then ask the vision model.
    try:
        frames = []
        for _ in range(3):
            frames.append(latest)
            time.sleep(0.3)
        doing, line = vision.ask(frames, zone["activity"], zone["box"], people if zone["action"] == "talk" else 0, person_boxes)
        print(f"{zone['name']}: doing={doing} {line}")
        if doing:
            state["last_spoken"] = time.time()
            if zone["action"] == "talk":
                with talking:  # one conversation at a time
                    sting = f"sounds/stings/{config.PROFILE}.wav"
                    if os.path.exists(sting):
                        subprocess.run(["afplay", sting])  # the profile's sound, like a sitcom bass riff
                    conversation.talk(line or zone["phrase"])
            else:
                speak(line or zone["phrase"])
        else:
            # Not the real activity yet: look again later, not every dwell (each look costs a model call)
            state["spoken"] = False
            state["entered"] = time.time()
            state["next_check"] = time.time() + config.RECHECK_SECONDS
    except Exception as e:
        print(f"{zone['name']}: model check failed ({e}), using the fixed phrase")
        state["last_spoken"] = time.time()  # keep the cooldown, or failures repeat the phrase
        speak(zone["phrase"])
    finally:
        state["checking"] = False


def door_event(kind):
    # Someone came in (greet, then talk) or went out (a quick reminder)
    event = config.DOOR[kind]
    line = event["phrase"]
    try:
        frames = [latest]
        _, said = vision.ask(frames, event["activity"], config.DOOR_BOX, people, person_boxes)
        line = said or line
    except Exception as e:
        print(f"door: model failed ({e}), using the fixed phrase")
    print(f"door {kind}: {line}")
    if kind == "out":
        speak(line)
        return
    with talking:
        sting = f"sounds/stings/{config.PROFILE}.wav"
        if os.path.exists(sting):
            subprocess.run(["afplay", sting])
        conversation.talk(line)


def trigger(zone, state, now):
    # What a zone does when it fires; its config "action" picks one of these
    if zone["action"] == "sound":
        print(f"{zone['name']}: playing {zone['sound']}")
        play(zone)
        state["last_spoken"] = now
    elif spending.over_limit():
        speak_free(zone["phrase"])  # over the local $ cap: fixed phrase, free voice
        state["last_spoken"] = now
    else:  # "talk" or "say": the vision model looks first, then talks or just speaks
        state["checking"] = True
        threading.Thread(target=check_and_speak, args=(zone, state), daemon=True).start()


def main():
    global people, person_boxes
    model = RFDETRBase()
    states = {zone["name"]: new_state() for zone in config.ZONES}
    entrance, last_door = door.Door(), 0.0
    threading.Thread(target=read_stream, daemon=True).start()
    threading.Thread(target=spending.watch, daemon=True).start()  # spending.csv every 15 min
    print("Watching the kitchen...")

    while True:
        frame = latest
        if frame is None:
            time.sleep(0.1)
            continue
        if time.time() - latest_time > STALE_SECONDS:
            view = frame.copy()
            cv2.putText(view, "No signal - check the phone", (40, 90), cv2.FONT_HERSHEY_SIMPLEX, 2.5, (0, 0, 255), 6)
            cv2.imshow("Kitchen counter (q to quit)", cv2.resize(view, None, fx=0.5, fy=0.5))
            if cv2.waitKey(500) & 0xFF == ord("q"):
                break
            continue

        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        detections = model.predict(rgb, threshold=config.THRESHOLD)
        # Foot point (bottom center) of every person or animal, with its class name
        found = [
            (CLASS_NAMES.get(int(c)), ((x1 + x2) / 2, y2), (x1, y1, x2, y2))
            for (x1, y1, x2, y2), c in zip(detections.xyxy, detections.class_id)
        ]

        person_boxes = [box for kind, _, box in found if kind == "person"]
        people = len(person_boxes)
        now = time.time()
        event = entrance.update([foot for kind, foot, _ in found if kind == "person"], now)
        if event and now - last_door > config.DOOR_COOLDOWN:
            last_door = now
            states["people"]["last_spoken"] = now  # the door greeting replaces the kitchen opener
            if spending.over_limit():
                speak_free(config.DOOR[event]["phrase"])
            else:
                threading.Thread(target=door_event, args=(event,), daemon=True).start()
        view = frame.copy()
        cv2.rectangle(view, config.DOOR_BOX[:2], config.DOOR_BOX[2:], (40, 90, 160), 4)
        for zone in config.ZONES:
            kinds = zone.get("detect", ["person"])
            occupied = any(kind in kinds and inside(foot, zone["box"]) for kind, foot, _ in found)
            state = states[zone["name"]]
            # Cooldown caps model calls and chatter when someone lingers or comes and goes
            cooling = now - state["last_spoken"] < zone.get("cooldown", config.COOLDOWN_SECONDS) or now < state["next_check"]
            if update_zone(state, occupied, now, zone["dwell"]):
                if state["checking"] or cooling:
                    state["spoken"] = False  # not now: fire again once the check or cooldown is over
                else:
                    trigger(zone, state, now)
            draw_zone(view, zone, states[zone["name"]], now)

        watched = {k for zone in config.ZONES for k in zone.get("detect", ["person"])}
        for kind, foot, box in found:
            if kind not in watched:
                continue
            x1, y1, x2, y2 = (int(v) for v in box)
            cv2.rectangle(view, (x1, y1), (x2, y2), (255, 160, 0), 3)
            cv2.circle(view, (int(foot[0]), int(foot[1])), 12, (0, 255, 255), -1)
            cv2.putText(view, kind, (x1, y1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (255, 160, 0), 3)

        cv2.imshow("Kitchen counter (q to quit)", cv2.resize(view, None, fx=0.5, fy=0.5))
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break


def draw_zone(view, zone, state, now):
    # Green while someone is in the zone, with seconds waited so far
    color = (0, 200, 0) if state["entered"] is not None else (0, 0, 255)
    x1, y1, x2, y2 = zone["box"]
    cv2.rectangle(view, (x1, y1), (x2, y2), color, 4)
    label = zone["name"]
    if state["entered"] is not None:
        label += f" {min(now - state['entered'], zone['dwell']):.0f}/{zone['dwell']}s"
    cv2.putText(view, label, (x1, max(y1 - 12, 30)), cv2.FONT_HERSHEY_SIMPLEX, 1.4, color, 3)


if __name__ == "__main__":
    if len(sys.argv) > 1:  # python main.py savta: pick a profile for this run
        config.PROFILE = sys.argv[1]
    if config.PROFILE not in profiles.PROFILES:
        raise SystemExit(f"Unknown profile {config.PROFILE}, pick one of: {', '.join(profiles.PROFILES)}")
    print(f"Profile: {config.PROFILE}")
    main()
