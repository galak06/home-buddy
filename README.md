# home-buddy

A phone camera watches the kitchen. When someone stays in a zone, a vision model checks what they are really doing and says a funny Hebrew line, then talks with them. It greets people coming in through the brown door and reminds people leaving. Faces and the fridge photos are pixelated on the Mac before any picture is uploaded.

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
- `conversation.py`, `voice.py`: listens and answers; the AI voice with the Mac `say` fallback
- `memory.py`: what was said today, kept for 2 days
- `openrouter.py`, `spending.py`: API calls, cost log and spending cap
- `config.py`, `profiles.py`: all settings and personalities
- `notes/`: model research and review notes
