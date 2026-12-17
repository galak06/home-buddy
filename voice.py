import base64
import json
import socket
import subprocess
import threading
import time
import urllib.parse
import urllib.request

import sounddevice as sd

import config
import profiles
import openrouter
import spending


def system():
    return (
        "You are only a text-to-speech voice for an Israeli home. "
        "Read the text inside <say> aloud, word for word, in natural, expressive Israeli Hebrew, "
        f"sounding like {profiles.PROFILES[config.PROFILE]['tts_style']}. Never add, answer, or change anything."
    )


_talking = 0  # how many lines are being spoken right now
recent = []  # (time, text) of her last lines: the mic hears her too, also a moment after she stops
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
    recent[:] = [(t, line) for t, line in recent if time.time() - t < 30][-2:] + [(time.time(), text)]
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
    recent[:] = [(t, line) for t, line in recent if time.time() - t < 30][-2:] + [(time.time(), text)]
    _speaking(1)
    try:
        _speak(text)
        time.sleep(0.5)  # the room's echo of her last word
    finally:
        _speaking(-1)


class PhoneSpeaker:
    """Streams 16-bit mono samples to the Sara speaker app; leaving waits until the phone has played them."""

    def __init__(self, rate):
        host = urllib.parse.urlparse(config.PHONE).hostname
        self.sock = socket.create_connection((host, config.PHONE_SPEAKER_PORT), timeout=3)
        self.sock.settimeout(30)
        self.sock.sendall(f"PCM {rate}\n".encode())

    def write(self, data):
        self.sock.sendall(data)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        try:
            self.sock.shutdown(socket.SHUT_WR)
            self.sock.recv(16)  # "done": the phone played the last sample
        finally:
            self.sock.close()


def output(rate=24000):
    # The phone's speaker when it is set and reachable, else the Mac's
    if config.PHONE_SPEAKER:
        try:
            return PhoneSpeaker(rate)
        except OSError as e:
            print(f"  phone speaker unreachable ({e}), using the Mac")
    return sd.RawOutputStream(samplerate=rate, channels=1, dtype="int16")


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
        with urllib.request.urlopen(openrouter.request(body), timeout=30) as resp, output() as out:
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


if __name__ == "__main__":
    # The phone protocol against a fake phone on this Mac: header, samples, then "done"
    got = []
    server = socket.create_server(("127.0.0.1", 0))
    def phone():
        conn, _ = server.accept()
        got.append(conn.makefile("rb").read())
        conn.sendall(b"done\n")
        conn.close()
    threading.Thread(target=phone, daemon=True).start()
    config.PHONE, config.PHONE_SPEAKER_PORT = "http://127.0.0.1:8080", server.getsockname()[1]
    with PhoneSpeaker(24000) as out:
        out.write(b"\x01\x02\x03\x04")
    assert got == [b"PCM 24000\n\x01\x02\x03\x04"], got
    print("voice self-check ok")
