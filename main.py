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
import detect_room
import door
import table
import wake
import memory
import phone
import shopping
import portal
import vision
import voice
from zone import Zone

# No new frame for this long = the phone dropped: show No signal and stop detecting
STALE_SECONDS = 3

CLASS_NAMES = dict(COCO_CLASSES)
WINDOW = "Home buddy (q to quit)"


def speak(phrase):
    memory.add("עוזר", phrase)  # one-off lines (door, table) show on the portal and count as said today
    threading.Thread(target=voice.speak, args=(phrase,), daemon=True).start()


def play(zone):
    # Sound zones skip the model: play the file, or say the fallback until the file exists
    path = os.path.join(os.path.dirname(__file__), zone["sound"])
    times = zone.get("repeat", 1)
    if os.path.exists(path):
        threading.Thread(target=lambda: [subprocess.run(["afplay", path]) for _ in range(times)], daemon=True).start()
    else:
        voice.say(" ".join([zone["phrase"]] * times), wait=False)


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


def start_sting():
    # The profile's sound (a sitcom bass riff...), started right away so there is no silence while the AI looks
    path = os.path.join(os.path.dirname(__file__), "sounds", "stings", f"{config.PROFILE}.wav")
    return subprocess.Popen(["afplay", path]) if config.STING and os.path.exists(path) else None


def converse(line, sting):
    # One conversation at a time; a trigger during one is dropped, not queued
    if not talking.acquire(blocking=False):
        return
    try:
        if sting:
            sting.wait()
        conversation.talk(line)
    finally:
        talking.release()


def quiet_hours(hour):
    start, end = config.QUIET_HOURS
    return start <= hour or hour < end if start > end else start <= hour < end


def can_speak():
    # She speaks on her own only when not in a conversation, not told to sleep, not at night,
    # and not right after being ignored; her name always works (wake_up does not ask this)
    return (not talking.locked() and not conversation.asleep.is_set()
            and not quiet_hours(time.localtime().tm_hour) and not phone.dark() and time.time() >= conversation.quiet_until)


def respond(line, talk, sting):
    # "talk" opens a conversation; otherwise the line is just spoken
    if talk:
        converse(line, sting)
    else:
        speak(line)


def check_and_speak(zone):
    # Runs in a thread: a few frames ~0.3 s apart, then ask the vision model.
    talk = zone["action"] == "talk"
    try:
        if not can_speak():
            zone.retry_later(time.time())  # talking, asleep or quiet time: try again later, and don't pay for a look
            return
        sting = start_sting() if talk else None
        frames, heads = [], []
        for _ in range(3):
            frames.append(latest)
            heads += person_boxes  # every box seen while grabbing, so a moving head is covered in every frame
            time.sleep(0.3)
        doing, line = vision.ask(frames, zone["activity"], zone["box"], people if talk else 0, heads)
        print(f"{zone['name']}: doing={doing} {line}")
        if not can_speak():
            zone.retry_later(time.time())  # told to sleep, or a talk started, while the model was looking
        elif not doing:
            zone.retry_later(time.time())  # each look costs a model call, so not every dwell
        else:
            zone.spoke(time.time())
            respond(line or zone["phrase"], talk, sting)
    except Exception as e:
        print(f"{zone['name']}: model check failed ({e}), using the fixed phrase")
        zone.spoke(time.time())  # keep the cooldown, or failures repeat the phrase
        speak(zone["phrase"])
    finally:
        zone.checking = False


def door_event(kind):
    # Someone came in (greet, then talk) or went out (a quick reminder)
    if not can_speak():
        return
    event = config.DOOR[kind]
    sting = start_sting() if kind == "in" else None
    line = event["phrase"]
    try:
        _, said = vision.ask([latest], event["activity"], config.DOOR_BOX, people, person_boxes)
        line = said or line
    except Exception as e:
        print(f"door: model failed ({e}), using the fixed phrase")
    if not can_speak():
        return  # a talk started, or she was told to sleep, while the model was looking
    print(f"door {kind}: {line}")
    respond(line, kind == "in", sting)


def table_check():
    # A meal just ended: one look at the table, and a nudge only if dishes were left on it
    try:
        dishes, line = vision.ask([latest], config.TABLE["activity"], config.TABLE_BOX, people, person_boxes)
    except Exception as e:
        print(f"table: model failed ({e})")
        return
    print(f"table: dishes={dishes} {line}")
    if dishes and line and can_speak():
        speak(line)


def wake_up(audio, sure=lambda: False):
    # Someone said her name: take the mic now (so the listener stops) and answer in a thread
    if not talking.acquire(blocking=False):
        return
    if spending.over_limit():
        talking.release()
        voice.say("נגמר לי התקציב, נדבר מחר", wait=False)
        return

    def run():
        try:
            # the talk model often drops the name from its transcript: when the Mac heard it for sure, any real words will do
            conversation.talk(None, first_audio=audio, must_hear=lambda heard: wake.has_name(heard) or (sure() and heard.strip()), sure=sure)
        finally:
            talking.release()
    threading.Thread(target=run, daemon=True).start()


def trigger(zone, now):
    # What a zone does when it fires; its config "action" picks one of these
    if not can_speak():
        zone.retry_later(now)  # asleep, night, ignored or mid-talk: animal sounds and fixed lines wait too
        return
    if zone["action"] == "sound":
        print(f"{zone['name']}: playing {zone['sound']}")
        play(zone)
        zone.spoke(now)
    elif spending.over_limit():
        voice.say(zone["phrase"], wait=False)  # over the local $ cap: fixed phrase, free voice
        zone.spoke(now)
    else:  # "talk" or "say": the vision model looks first, then talks or just speaks
        zone.checking = True
        threading.Thread(target=check_and_speak, args=(zone,), daemon=True).start()


def detect(model, frame):
    """(class name, foot point = bottom center, box) of everything the model finds."""
    detections = model.predict(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB), threshold=config.THRESHOLD)
    return [
        (CLASS_NAMES.get(int(c)), ((x1 + x2) / 2, y2), (x1, y1, x2, y2))
        for (x1, y1, x2, y2), c in zip(detections.xyxy, detections.class_id)
    ]


def draw_found(view, found, watched):
    for kind, foot, box in found:
        if kind not in watched:
            continue
        x1, y1, x2, y2 = (int(v) for v in box)
        cv2.rectangle(view, (x1, y1), (x2, y2), (255, 160, 0), 3)
        cv2.circle(view, (int(foot[0]), int(foot[1])), 12, (0, 255, 255), -1)
        cv2.putText(view, kind, (x1, y1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (255, 160, 0), 3)


def show(view, wait_ms=1):
    """Show the frame at half size; True when q was pressed."""
    cv2.imshow(WINDOW, cv2.resize(view, None, fx=0.5, fy=0.5))
    return cv2.waitKey(wait_ms) & 0xFF == ord("q")


def main():
    global people, person_boxes
    model = RFDETRBase()
    zones = [Zone(cfg) for cfg in config.ZONES]
    by_name = {z["name"]: z for z in zones}
    watched = {kind for z in zones for kind in z.detect}
    entrance, last_door = door.Door(), 0.0
    dining = table.Table()
    threading.Thread(target=read_stream, daemon=True).start()
    threading.Thread(target=spending.watch, daemon=True).start()  # spending.csv every 15 min
    memory.prune()  # old lines go even on days nobody talks
    portal.status = lambda: {"talking": talking.locked() or voice.speaking(), "people": people,
                             "night": quiet_hours(time.localtime().tm_hour) or phone.dark()}
    portal.start()
    if config.WAKE:
        # the listener pauses in conversations and while she speaks, so it never hears her own voice
        busy = lambda: talking.locked() or voice.speaking()
        threading.Thread(target=wake.listen, args=(busy, wake_up, conversation.listening.is_set), daemon=True).start()
    print("Home buddy is watching...")

    threading.Thread(target=detect_room.watch, args=(lambda: latest,), daemon=True).start()
    conversation.camera = lambda: (latest, list(person_boxes))  # she sees the room while she talks
    phone.start(lambda: phone.screen_text(
        "😴 ישנה" if conversation.asleep.is_set() else "🗣 מדברת" if voice.speaking()
        else "🤔 חושבת" if talking.locked() else "🌙 חושך, שקט" if phone.dark() else "👂 מקשיבה",
        [(end - time.time(), label) for end, label in conversation.timers if end > time.time()],
        shopping.items()))
    while True:
        frame = latest
        if frame is None:
            time.sleep(0.1)
            continue
        if time.time() - latest_time > STALE_SECONDS:
            view = frame.copy()
            cv2.putText(view, "No signal - check the phone", (40, 90), cv2.FONT_HERSHEY_SIMPLEX, 2.5, (0, 0, 255), 6)
            if show(view, 500):
                break
            continue

        if phone.still():  # the phone's own motion detection: nothing moved, so the scene is as before
            portal.frame = frame  # the live picture keeps going, just without new boxes
            if show(frame, 200):
                break
            continue
        found = detect(model, frame)

        person_boxes = [box for kind, _, box in found if kind == "person"]
        people = len(person_boxes)
        now = time.time()
        event = entrance.update([foot for kind, foot, _ in found if kind == "person"], now)
        if event and now - last_door > config.DOOR_COOLDOWN and can_speak():
            last_door = now
            by_name["people"].spoke(now)  # the door greeting replaces the kitchen opener
            if spending.over_limit():
                voice.say(config.DOOR[event]["phrase"], wait=False)
            else:
                threading.Thread(target=door_event, args=(event,), daemon=True).start()
        if dining.update([foot for kind, foot, _ in found if kind == "person"], now) \
                and can_speak() and not spending.over_limit():
            threading.Thread(target=table_check, daemon=True).start()
        view = frame.copy()
        cv2.rectangle(view, config.DOOR_BOX[:2], config.DOOR_BOX[2:], (40, 90, 160), 4)
        cv2.rectangle(view, config.TABLE_BOX[:2], config.TABLE_BOX[2:], (60, 160, 60), 4)
        for zone in zones:
            if zone.update(zone.occupied(found), now):
                trigger(zone, now)
            zone.draw(view, now)
        draw_found(view, found, watched)
        portal.frame = view
        if show(view):
            break


if __name__ == "__main__":
    if len(sys.argv) > 1:  # python main.py savta: pick a profile for this run
        config.PROFILE = sys.argv[1]
    if config.PROFILE not in profiles.PROFILES:
        raise SystemExit(f"Unknown profile {config.PROFILE}, pick one of: {', '.join(profiles.PROFILES)}")
    print(f"Profile: {config.PROFILE}")
    main()
