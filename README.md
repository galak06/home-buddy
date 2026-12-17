# home-buddy

A phone camera watches a room of your home: the kitchen, the living room, a kids' room or the office (`ROOM` in `.env`: she looks at the camera and recognizes the room by herself, at setup and while running). When someone stays in a zone, a vision model checks what they are really doing and says a funny Hebrew line, then talks with them. It greets people coming in through the front door and reminds people leaving. Faces and the fridge photos are pixelated on the Mac before any picture is uploaded.

Her name is **שרה** (`config.NAME`). Say it any time ("שרה, מה השעה?") and she answers. Tell her "שרה, לכי לישון" and she stays silent (no lines, door greetings or animal sounds) until her name is called again; the camera keeps watching. A restart wakes her.

## Setup

**What you need:** a Mac with Apple silicon (M1 or later) with Python 3.11, an old Android phone, home Wi-Fi, and an OpenRouter account with a few dollars of credit. About 20 minutes.

### Quick start

1. On the phone: install **IP Webcam** (by Pavel Khlebovich) from Google Play, turn on **Audio mode** and **Prevent going to sleep**, and tap **Start server**.
2. On the Mac:
   ```
   git clone https://github.com/galak06/home-buddy.git && cd home-buddy
   ./setup.sh
   ```
   It installs the packages, asks for the phone address and your OpenRouter key (saved only in `.env`), and puts a **Sara** app on the desktop.
3. Mark the room once: `.venv/bin/python pick_zones.py`. Then set `DOOR_BOX` (the entrance door) and `TABLE_BOX` (the dining table) in `config.py`: pixel boxes `(x1, y1, x2, y2)` on the full camera frame. If one is not in view, put its box in an empty corner.
4. Double-click **Sara**. Say "שרה, מה שלומך?" near the phone.

The steps below are the same setup by hand, with more detail.

### 1. The phone (camera and mic)

1. Install **IP Webcam** (by Pavel Khlebovich) from Google Play.
2. In the app settings:
   - **Audio mode**: enabled (she listens through the phone mic).
   - **Video resolution**: 1920x1080 is enough.
   - Turn on **Prevent going to sleep** and keep the phone on its charger.
3. Tap **Start server**. The screen shows an address like `http://192.168.1.20:8080`.
4. In your router, give the phone a fixed (reserved) IP, so the address never changes.
5. Mount the phone where it sees the room. If the picture is sideways or upside down, fix it in the app (**Video orientation**).
6. Put the address in `.env` (setup.sh does this): `PHONE_ADDRESS=http://<phone address>:8080`.
   Check it: open `http://<phone address>:8080` in a browser on the Mac; you should see the camera.

### 2. The Mac

1. Python 3.11 and the packages:
   ```
   python3.11 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   ```
2. The first run downloads two models (RF-DETR for people and pets, and Whisper for her name, about 0.5 GB together), so the first start takes a few minutes.

### 3. The OpenRouter key

1. At openrouter.ai: sign up, add credit ($5 lasts a long time), and create an API key.
2. Put it in `.env` in this folder (never committed):
   ```
   HOME_BUDDY_OPENROUTER_KEY=sk-or-...
   ```
   Then `chmod 600 .env`. Never paste the key into a chat or a file you share.
3. Privacy needs no account setting: every call asks for zero data retention and no training.
4. The spending cap is `SPEND_LIMIT_USD` in `config.py` ($5). Past it she switches to the free Mac voice and stops calling the models.

### 4. The zones

Draw the areas she watches (people, the door, the table) on a live frame and paste the boxes it prints into `config.py`:
```
.venv/bin/python pick_zones.py [zone names]
```

### 5. The app and the desktop icon

`./setup.sh` builds `~/Applications/Sara.app` from `sara.applescript` (with this folder's path) and puts a Sara icon on the desktop. Moved the folder? Run `./setup.sh` again.

### 6. First start

Double-click **Sara** on the desktop. The portal opens in the browser (http://127.0.0.1:8765) with the live camera. Say "שרה, מה שלומך?" near the phone; she should answer within a few seconds. To stop her, quit the app (Cmd+Q).

**If something does not work:** no video means the phone server is off or its address changed (step 1). No answer to her name: check the phone mic is on (Audio mode) and look at `sara.log`. "Over the limit": raise `SPEND_LIMIT_USD` or add credit.


## Run

```
.venv/bin/python main.py [profile]
```

Profiles are in `profiles.py`: `fan` (the default: a supportive friend who praises real effort she sees) and `natural` (talks like a friend at home, humor only when it fits); switch in the page's profile menu. Press `q` in the window to quit.

The first run downloads the local Whisper model for the wake word (`WAKE_MODEL`, about 0.5 GB).

## Cloud or local models

Two jobs already run on the Mac for free: spotting people and pets (RF-DETR) and hearing her name (Whisper). Three jobs use cloud models through OpenRouter, because that is where the Hebrew is good and the answers are fast:

| Job | Model now (`config.py`) | Measured cost |
|---|---|---|
| See what someone is doing and write her line | `VISION_MODEL` = anthropic/claude-haiku-5.5 | ~$0.0002 a look |
| Hear the answer and reply | `TALK_MODEL` = google/gemini-3.8-flash | ~$0.001 a turn |
| Her voice | `TTS_MODEL` = openai/gpt-audio-mini | ~$0.0005 a line |

A day of normal family use costs a few cents. Any model on openrouter.ai can be swapped in by changing its name in `config.py`.

**Why not all local?** Measured and researched on an M2 (notes/research-local-models.md): a local vision model such as gemma4 takes about 3 to 8 seconds a look and its Hebrew is weak, there is no good local Hebrew voice (only the robotic macOS Carmit), and a local model needs 16 GB of memory beside everything else. So the cloud is faster, funnier and sounds human, for a few cents a day.

**Past the spending cap:** she falls back to the free Mac voice and fixed lines, while detection and the wake word keep running locally.

**Privacy either way:** only short moments are sent (a frame when someone is in a zone, a few seconds of audio after her name), faces are blurred first, and every request asks the provider for zero data retention and no training.

## Her voice from the phone (optional)

By default she talks through the Mac's speakers. The small **Sara speaker** Android app (in `android/`, about 150 lines of Java) plays her voice from the phone instead, so it comes from where the camera is. It runs next to IP Webcam and listens on port 8081 on your home Wi-Fi.

1. Build it (needs Java 17 and the Android command-line tools; no Android Studio):
   `brew install openjdk@17 && brew install --cask android-commandlinetools && sdkmanager "platforms;android-36" "build-tools;36.0.0"`, then `./android/build.sh`
2. On the phone: Settings, About phone, tap Build number 7 times; then Developer options, Wireless debugging on, Pair device with pairing code.
3. On the Mac: `adb pair <ip:port> <code>`, then `adb connect <ip:port shown under Wireless debugging>`, then `./android/build.sh install`
4. Open **Sara speaker** on the phone once (allow notifications), and add `PHONE_SPEAKER=1` to `.env`.

If the phone app can't be reached she falls back to the Mac's speakers. Tested on a Galaxy S10+ (Android 12). On Samsung, set Settings, Apps, Sara speaker, Battery to **Unrestricted** so it is not stopped at night, and open the app once after the phone restarts.

## She learns how you talk

What the people at home say to her is kept on the Mac for 30 days (`memory.jsonl`); her own lines only for 2. Each answer sees the latest 40 of their sentences and copies their words, slang and tone, without quoting them. Every 20 new sentences she also updates `household.json`, a short lasting profile of how your home talks (slang, nicknames, recurring topics, how you like answers), kept for good and read before every answer. Delete `memory.jsonl` and `household.json` to start fresh.

## Speed

`python bench.py 5` times one answer step by step with a test phrase, without playing anything (about $0.005 a run). Measured 2026-12-17, until her first sound after you stop talking: **6.4 s median, 12.5 s worst** before, **4.6 s median, 5.0 s worst** after two changes:
- The talk model goes to Google's priority tier first (`TALK_PROVIDERS`): same model and the same zero-retention rule, but no 10-50 s waits. It costs about 1.8x per answer (about $0.0016 instead of $0.0009).
- The second local name check runs while the talk model already works, instead of before it.

Where the rest goes: 0.8 s waiting for silence, 0.6 s local name check, 2.5 s talk model, 0.7 s until the voice starts. Since she also sees the camera while talking, the talk model takes about 1 s more.

A short "אהה, רגע" before each answer exists (`ACK = True` in `config.py`, sounds cached per voice in `sounds/ack/`) but is off: at home it felt odd. Keep-alive connections were measured and not worth it (the TLS handshake is 0.03-0.1 s).

## Moving her to another room

Move the phone and she notices: when the picture changes and stays changed, she asks the vision model which room it is (a tiny, face-blurred frame, about $0.0002). Two matching answers in a row save the new `ROOM` in `.env` and restart her in it, in about 45 seconds. The portal shows the room at the top (📍). The door and table boxes in `config.py` are not per room yet: after a move, mark them again or put them in an empty corner.

## Conversation context

A new conversation within `CONTEXT_MINUTES` (15) of the last one picks it up again ("שרה, כמה זה 2 ועוד 2?" ... "ועוד 3?" still works).

Every answer the talk model gets, all of it capped so it never grows:
- who she is: the character, her name, that "שרה" means her, that she has a camera, the rules
- the time and day
- what she learned about your home (`household.json`, up to 120 words)
- your latest 40 sentences from earlier days (kept 30 days)
- what was said today (last 20 lines, kept 2 days)
- the shopping list
- this conversation (and the last one, within 15 minutes)
- your voice (up to 12 s) and the current camera frame (768 px wide, faces blurred)

About 900 words of text per call. Everything is stored only on the Mac and sent with zero data retention.

**Short answers:** one sentence, up to 8 words, no closing question unless she needs something. A conversation ends after an answer that asks nothing (at most `MAX_TURNS`, 4).

## When she stays quiet

She speaks on her own only when it fits; her name always works.
- **Night:** silent between `QUIET_HOURS` (23:00 to 07:00): no opening lines, door greetings or animal sounds.
- **Ignored:** if nobody answers her opening line `IGNORED_LIMIT` times in a row (2), she keeps quiet for an hour.
- **Not her business:** the vision model skips people on the phone, in a serious talk or an argument, sad, or focused on something. In a conversation she also stays out of people talking to each other.
- **Asleep:** "שרה, לכי לישון" until her name is called (instructions still waiting in line are dropped).
- **Quiet for an hour:** the portal button. Calling her name ends any quiet pause.

## Wake word

The Mac listens to the phone mic and checks every spoken phrase for her name with local Whisper (`mlx-whisper`); nothing is uploaded until it hears it. Then the conversation model must also hear the name (or, when the Mac heard it clearly, any real words), so noise and TV rarely wake her. A lone "שרה" that the second local check does not confirm is dropped on the Mac before any paid call: most false wakes cost nothing. "היא שרה" (the verb, "she sings") does not count. Turn it off with `WAKE = False`.

**Instruction queue:** she keeps listening while she talks or waits for the model. "שרה, תוסיפי חלב" said then waits in line (up to 3) and is handled right after, in order. Her own voice, also the echo just after she stops, never counts as an instruction.

**When the model is slow:** if the conversation model fails or times out, she says so out loud ("סליחה, נתקעתי לרגע") instead of going silent.

## Animals

A dog in view gets three meows, a cat a bark (at most every 2 minutes; `repeat` and `cooldown` in `ZONES`).

## Timer and shopping list

"שרה, שימי טיימר 12 דקות לפסטה": a bell and a spoken line when it ends (even asleep; timers are lost on a restart).
"שרה, תוסיפי חלב לרשימה", "מה יש ברשימה?", "קניתי הכל": the list lives in `shopping.txt` on the Mac.

## Mac app

`~/Applications/Sara.app` (built by `setup.sh` from `sara.applescript`): opening it first runs `update.sh` (pulls the newest `main` from GitHub; skipped when offline, off `main` or with local changes; reinstalls packages if `requirements.txt` changed), then starts her and opens the portal, quitting it (Dock or Cmd+Q) stops her. Output goes to `sara.log`; the run before is kept as `sara.log.1`.

## Portal

While she runs, http://127.0.0.1:8765 shows the live camera (with the zone boxes), her state (listening / talking / asleep, people in view), a live mic meter (listening / recording an answer / talking / disconnected), one sleep/wake toggle and a quiet-for-an-hour toggle (highlighted while on, with a confirmation after every click), a character list, a box to make her say something out loud, running timers, the shopping list (add, or ✕ to remove), spending per day for the last week, the models in use, the spend, every line she said and heard (2 days) and every model call with its cost. Local to the Mac only: faces are not blurred on this page.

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
- `mic.py`: one mic connection; every chunk goes into one ordered queue that the wake listener and the conversation both read (self-check: run the file)
- `wake.py`: wake word on the phone mic, and the instruction queue (self-check: run the file)
- `android/`: the Sara speaker phone app (plain Java, `build.sh` builds and installs it)
- `memory.py`: what was said today, kept for 2 days
- `table.py`: dishes left on the table after a meal (self-check: run the file)
- `shopping.py`: the shopping list (self-check: run the file)
- `portal.py`: the web page (self-check: run the file)
- `detect_room.py`: guesses the room from one tiny camera frame, and while she runs notices a move and switches rooms (self-check: run the file)
- `openrouter.py`, `spending.py`: API calls, cost log and spending cap
- `bench.py`: times each step of one answer
- `config.py`, `profiles.py`: all settings and personalities
- `notes/`: model research and review notes

## Contributing

`main` is protected: no direct pushes, also for the owner. Work on a branch, open a pull request, and merge it once the `checks` CI job passes (`.github/workflows/ci.yml`: `ruff check --select F .` and the self-checks that need no camera or mic). Run the same before pushing:

```
ruff check --select F . --exclude .venv
for f in shopping door table zone memory phone mic; do .venv/bin/python $f.py; done
```

## License

MIT, see `LICENSE`. The animal sounds in `sounds/` keep their own licenses (`sounds/CREDITS.md`).
