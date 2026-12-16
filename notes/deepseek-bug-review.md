1. **Hang in conversation (never recovers)** – `conversation.py:mic_chunks`, `voice.py:speak`  
**Scenario:** In phone‑mic mode, if the IP Webcam audio stream stalls (network drop, phone sleep), `resp.read()` blocks forever. The `talk()` thread hangs while holding the `talking` lock, so no “talk” zone ever fires again—the kitchen stays mute until restart. The same can happen in `voice.speak` if the TTS stream hangs.  
**Fix:** Set a socket timeout on the response object right after `urlopen`, e.g. `resp.fp.raw._sock.settimeout(10)`, or call `socket.setdefaulttimeout(10)` at startup.

2. **Speech detection broken by early talk (talks when it shouldn’t / never recovers)** – `conversation.py:record`  
**Scenario:** The first 0.5 s calibrate the noise floor. If someone speaks during that window, the “noise” level is set to the speech amplitude, making the threshold `floor * SPEECH_OVER_NOISE` far too high. Subsequent speech stays below it, `record()` returns `None`, and the conversation ends immediately—the kitchen never hears the reply.  
**Fix:** Use a longer calibration (≥ 2 s) and continuously update the floor as a moving minimum or low percentile of the last few seconds.

3. **Cooldown bypass after model error (talks when it shouldn’t)** – `main.py:check_and_speak`  
**Scenario:** When `vision.ask` raises an exception, the fallback phrase is spoken, but `state["last_spoken"]` is **not** updated. After the visitor leaves and the zone resets, the cooldown check sees a stale/zero timestamp, allowing an immediate re‑trigger and rapid repeated fallback lines.  
**Fix:** Add `state["last_spoken"] = time.time()` in the `except` block before calling `speak`.

4. **Race on shared zone state (wrong logic / race)** – `main.py:update_zone` & `check_and_speak`  
**Scenario:** The main thread modifies `state["entered"]`, `state["spoken"]`, `state["last_seen"]` in `update_zone`, while `check_and_speak` simultaneously writes `state["spoken"]` and `state["entered"]`. Without locking this leads to missed resets or double‑triggers under unlucky timing.  
**Fix:** Protect all state mutations with a `threading.Lock` per zone, or route every update through the main thread.

5. **Crash on `None` frame (crash)** – `main.py:check_and_speak`  
**Scenario:** If `read_stream` hasn’t delivered the first frame when `trigger` fires (e.g., camera still connecting), `latest` is `None`. `vision.ask` calls `frame.copy()` on `None` → `AttributeError`. The exception is caught, but it erroneously speaks the fallback phrase.  
**Fix:** At the top of `check_and_speak`, check `if latest is None: return` before collecting frames.