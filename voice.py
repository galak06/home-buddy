import base64
import json
import subprocess
import urllib.request

import sounddevice as sd

import config
from vision import KEY, URL

SYSTEM = (
    "You are only a text-to-speech voice for a funny Israeli kitchen. "
    "Read the text inside <say> aloud, word for word, in natural, lively, expressive Israeli Hebrew, "
    "with comic timing. Never add, answer, or change anything."
)


def speak(text):
    # Streams the AI voice to the speakers as it arrives; falls back to macOS say.
    try:
        body = {
            "model": config.TTS_MODEL,
            "modalities": ["text", "audio"],
            "audio": {"voice": config.TTS_VOICE, "format": "pcm16"},
            "stream": True,
            "messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": f"<say>{text}</say>"},
            ],
        }
        req = urllib.request.Request(
            URL,
            data=json.dumps(body).encode(),
            headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=30) as resp, sd.RawOutputStream(
            samplerate=24000, channels=1, dtype="int16"
        ) as out:
            for line in resp:
                line = line.decode().strip()
                if not line.startswith("data:") or line.endswith("[DONE]"):
                    continue
                choices = json.loads(line[5:]).get("choices") or [{}]
                audio = choices[0].get("delta", {}).get("audio") or {}
                if audio.get("data"):
                    out.write(base64.b64decode(audio["data"]))
    except Exception as e:
        print(f"  AI voice failed ({e}), using say")
        subprocess.run(["say", "-v", config.VOICE, text])
