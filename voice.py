import base64
import json
import subprocess
import threading
import time
import urllib.request

import sounddevice as sd

import config
import profiles
import openrouter
import spending


def system():
    return (
        "You are only a text-to-speech voice for an Israeli kitchen. "
        "Read the text inside <say> aloud, word for word, in natural, expressive Israeli Hebrew, "
        f"sounding like {profiles.PROFILES[config.PROFILE]['tts_style']}. Never add, answer, or change anything."
    )


_talking = 0  # how many lines are being spoken right now
_lock = threading.Lock()


def speaking():
    # True while she speaks (and half a second after): the name listener must not hear her own voice
    return _talking > 0


def _speaking(delta):
    global _talking
    with _lock:
        _talking += delta


def say(text, wait=True):
    # The free macOS voice: the fallback, and the only voice once over the spending cap
    if not wait:
        threading.Thread(target=say, args=(text,), daemon=True).start()
        return
    _speaking(1)
    try:
        subprocess.run(["say", "-v", config.VOICE, text])
        time.sleep(0.5)
    finally:
        _speaking(-1)


def speak(text):
    # Streams the AI voice to the speakers as it arrives; falls back to macOS say.
    if spending.over_limit():
        return say(text)  # over the cap: the free voice, also for timers and wake replies
    _speaking(1)
    try:
        _speak(text)
        time.sleep(0.5)  # the room's echo of her last word
    finally:
        _speaking(-1)


def _speak(text):
    try:
        body = {
            "model": config.TTS_MODEL,
            "modalities": ["text", "audio"],
            "audio": {"voice": profiles.PROFILES[config.PROFILE]["tts_voice"], "format": "pcm16"},
            "stream": True,
            # No zero-retention voice exists; this call only carries the line it speaks, never pictures or voices
            "provider": {"data_collection": "deny"},
            "messages": [
                {"role": "system", "content": system()},
                {"role": "user", "content": f"<say>{text}</say>"},
            ],
        }
        usage = None
        with urllib.request.urlopen(openrouter.request(body), timeout=30) as resp, sd.RawOutputStream(
            samplerate=24000, channels=1, dtype="int16"
        ) as out:
            for line in resp:
                line = line.decode().strip()
                if not line.startswith("data:") or line.endswith("[DONE]"):
                    continue
                chunk = json.loads(line[5:])
                usage = chunk.get("usage") or usage
                choices = chunk.get("choices") or [{}]
                audio = choices[0].get("delta", {}).get("audio") or {}
                if audio.get("data"):
                    out.write(base64.b64decode(audio["data"]))
        openrouter.log_call(config.TTS_MODEL, usage)  # once per line, so a repeated usage chunk can't count twice
    except Exception as e:
        print(f"  AI voice failed ({e}), using say")
        say(text)
