import base64
import json
import subprocess
import urllib.request

import sounddevice as sd

import config
import profiles
import openrouter


def system():
    return (
        "You are only a text-to-speech voice for an Israeli kitchen. "
        "Read the text inside <say> aloud, word for word, in natural, expressive Israeli Hebrew, "
        f"sounding like {profiles.PROFILES[config.PROFILE]['tts_style']}. Never add, answer, or change anything."
    )


def say(text, wait=True):
    # The free macOS voice: the fallback, and the only voice once over the spending cap
    cmd = ["say", "-v", config.VOICE, text]
    if wait:
        subprocess.run(cmd)
    else:
        subprocess.Popen(cmd)


def speak(text):
    # Streams the AI voice to the speakers as it arrives; falls back to macOS say.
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
        with urllib.request.urlopen(openrouter.request(body), timeout=30) as resp, sd.RawOutputStream(
            samplerate=24000, channels=1, dtype="int16"
        ) as out:
            for line in resp:
                line = line.decode().strip()
                if not line.startswith("data:") or line.endswith("[DONE]"):
                    continue
                chunk = json.loads(line[5:])
                openrouter.log_call(config.TTS_MODEL, chunk.get("usage"))  # only the last chunk has usage
                choices = chunk.get("choices") or [{}]
                audio = choices[0].get("delta", {}).get("audio") or {}
                if audio.get("data"):
                    out.write(base64.b64decode(audio["data"]))
    except Exception as e:
        print(f"  AI voice failed ({e}), using say")
        say(text)
