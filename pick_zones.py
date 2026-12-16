import sys

import cv2

import config

cap = cv2.VideoCapture(config.CAMERA_URL)
ok, frame = cap.read()
cap.release()
if not ok:
    raise SystemExit(f"Could not read a frame from {config.CAMERA_URL}")

# Show the frame at half size so the whole picture fits on a laptop screen
SCALE = 2
small = cv2.resize(frame, (frame.shape[1] // SCALE, frame.shape[0] // SCALE))

# Optional zone names on the command line pick only those zones
wanted = sys.argv[1:]

boxes = {}
for zone in config.ZONES:
    if wanted and zone["name"] not in wanted:
        continue
    title = f"Draw {zone['name']}, then press Enter (c to skip)"
    x, y, w, h = cv2.selectROI(title, small, showCrosshair=False)
    cv2.destroyWindow(title)
    if w and h:
        boxes[zone["name"]] = (x * SCALE, y * SCALE, (x + w) * SCALE, (y + h) * SCALE)

print("Paste these boxes into config.py:")
for name, box in boxes.items():
    print(f'    {name}: "box": {box},')
