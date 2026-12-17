# home-buddy

A phone camera watches the kitchen. When someone stays in a zone, a vision model checks what they are really doing and says a funny Hebrew line, then talks with them. It greets people coming in through the brown door and reminds people leaving. Faces and the fridge photos are pixelated on the Mac before any picture is uploaded.

Her name is **שרה** (`config.NAME`). Say it any time ("שרה, מה השעה?") and she answers. Tell her "שרה, לכי לישון" and she stays silent (no lines, door greetings or animal sounds) until her name is called again; the camera keeps watching. A restart wakes her.

## Setup

1. Android phone: install **IP Webcam**, start the server, and put its address in `config.py` (`CAMERA_URL`, `PHONE_AUDIO_URL`).
2. Python 3.11 on the Mac:
   ```
   python3.11 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   ```
3. OpenRouter key in `.env` (not committed):
   ```
   HOME_BUDDY_OPENROUTER_KEY=sk-or-...
   ```
4. Draw the zones on a live frame and paste the boxes it prints into `config.py`:
   ```
   .venv/bin/python pick_zones.py [zone names]
   ```
5. Optional: `.venv/bin/python make_stings.py` writes the short sound per profile to `sounds/stings/` (played only with `STING = True`).

## Run

```
.venv/bin/python main.py [profile]
```

Profiles are in `profiles.py` (seinfeld, savta, sports, butler, coach, ...). Press `q` in the window to quit.

The first run downloads the local Whisper model for the wake word (`WAKE_MODEL`, about 0.5 GB).

## Wake word

Between conversations the Mac listens to the phone mic and checks every spoken phrase for her name with local Whisper (`mlx-whisper`); nothing is uploaded until it hears it. Then the conversation model must also hear the name (or, when the Mac heard it clearly, any real words), so noise and TV rarely wake her. "היא שרה" (the verb, "she sings") does not count. Turn it off with `WAKE = False`.

## Timer and shopping list

"שרה, שימי טיימר 12 דקות לפסטה": a bell and a spoken line when it ends (even asleep; timers are lost on a restart).
"שרה, תוסיפי חלב לרשימה", "מה יש ברשימה?", "קניתי הכל": the list lives in `shopping.txt` on the Mac.

## Mac app

`~/Applications/Sara.app` (built from `sara.applescript` with `osacompile -s -o ~/Applications/Sara.app sara.applescript`): opening it starts her and opens the portal, quitting it (Dock or Cmd+Q) stops her. Output goes to `sara.log`.

## Portal

While she runs, http://127.0.0.1:8765 shows the live camera (with the zone boxes), her state (listening / talking / asleep, people in view), buttons to put her to sleep or wake her and switch character, running timers, the shopping list (✕ removes an item), the models in use, the spend, every line she said and heard (2 days) and every model call with its cost. Local to the Mac only: faces are not blurred on this page.

## Spending

At `SPEND_LIMIT_USD` it stops calling paid models and uses the fixed phrases and the free Mac voice.

```
.venv/bin/python spending.py [--now]
```

prints spend per day and per model (from `spending.csv` and `calls.csv`).

## Files

- `main.py`: camera loop, detection, zones, door, what to say
- `zone.py`, `door.py`: when a zone fires; entering or leaving (self-checks: run the file)
- `vision.py`: pixelates faces, asks the vision model what is happening
- `conversation.py`, `voice.py`: listens and answers, sleep mode; the AI voice with the Mac `say` fallback
- `wake.py`: wake word on the phone mic (self-check: run the file)
- `memory.py`: what was said today, kept for 2 days
- `table.py`: dishes left on the table after a meal (self-check: run the file)
- `shopping.py`: the shopping list (self-check: run the file)
- `portal.py`: the web page (self-check: run the file)
- `openrouter.py`, `spending.py`: API calls, cost log and spending cap
- `config.py`, `profiles.py`: all settings and personalities
- `notes/`: model research and review notes
