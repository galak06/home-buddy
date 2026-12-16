**1. Robustness: fix Wi‑Fi drops first**  
`main.read_stream()` has no global try/except; an unhandled error kills the thread and leaves `latest` frozen. In `main()`, the live view freezes because the loop keeps drawing the stale frame.  

*Concrete fix*  
- In `read_stream`, wrap the whole loop in `while True: try: … except Exception as e: print(…); time.sleep(backoff)` with exponential backoff.  
- Add `latest_time` (updated before assigning `latest = frame`). In `main()` check if `time.time() - latest_time > 3`; if so, draw “No signal” and skip detection.

**2. Latency: start speaking faster**  
Current path: dwell (3 s) → 3 frames at 0.5 s apart (1.5 s) → vision model (∼1 s) → TTS first audio (∼0.5 s). Total ≈ 6 s before the user hears anything.  

*Low‑effort improvements*  
- Reduce `dwell` to 2 s (config).  
- Use `subprocess.Popen(["say", "-v", "Carmit", "…"])` *immediately* when dwell fires to play a filler like “חושב…”, then call the vision model. This uses only local resources and cuts perceived delay in half.  
- Set `LISTEN_SECONDS` to 5 s and `SILENCE_SECONDS` to 0.8 s – conversation will feel brisker.

**3. TV / noise rejection**  
`conversation.record()` sets a noise floor from the first 0.5 s, but constant background sound (TV) raises the floor and drowns speech.  

*Fix*  
- In `mic_chunks`, before returning, apply a high‑pass filter (cutoff around 300 Hz) to remove low‑frequency rumble, and keep only energy in the 300‑3400 Hz band. Or integrate a lightweight VAD (`webrtcvad`) that distinguishes speech from music/noise.

**4. Threading & failure isolation**  
`check_and_speak` holds the `talking` lock for the whole conversation (up to 10 turns). While locked, new triggers from other zones are delayed silently.  

*Change*  
- Convert `talking` to a `threading.Event` (“is_conversing”) and have `check_and_speak` skip entirely if the event is set (return without queuing). This prevents stale detection threads piling up. Document that only one conversation happens at a time.

**5. Modularity**  
The code is already cleanly split into `vision`, `voice`, `conversation`, `spending`. The dwell logic in `main.update_zone` is the only complex piece; it can stay.  

*Minor*: move `update_zone` into a separate `zone_tracker.py` so it can be tested independently.

**6. Privacy**  
Every motion clip and audio answer is sent to OpenRouter. For a privacy‑conscious owner, add an option to use a local vision model (e.g., a quantised LLaVA) and a local STT (Whisper) / TTS (macOS `say`) for fully offline operation. Document that the default route exposes kitchen activities to a cloud API.

**7. Cost**  
`spending.py` already enforces a hard limit. Add per‑call logging to `spending.csv` (add columns for model, tokens) so the owner can see exactly what drives cost and adjust cooldowns.

**What to change first**  
Implement the stream‑freeze fixes (#1) and the immediate filler sound (#2). Together they eliminate the most annoying user experience (frozen picture + dead air) without adding complexity.