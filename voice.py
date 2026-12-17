import base64
import json
import os
import random
import socket
import subprocess
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import wave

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


def play_file(path, times=1):
    """Plays a sound file (mp3, wav...) where her voice plays, the phone's speaker if set, in the background."""
    def run():
        with tempfile.TemporaryDirectory() as tmp:
            wav = os.path.join(tmp, "s.wav")
            subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16@24000", "-c", "1", path, wav], check=True)
            with wave.open(wav) as w:
                pcm = w.readframes(w.getnframes())
        _speaking(1)  # her own sound: the wake listener must not take it for speech
        try:
            with output(24000) as out:
                for _ in range(times):
                    out.write(pcm)
        finally:
            _speaking(-1)
    threading.Thread(target=run, daemon=True).start()


ACKS = ["אהה, רגע.", "רגע, רגע.", "אממ, שנייה."]  # one word alone makes the voice model improvise a speech  # a short sound the moment they stop talking, while the answer is still being written
ACK_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sounds", "ack")


def ack():
    """Plays a short "אהה" in her current voice right away; made once with the AI voice, then kept on the Mac."""
    if not config.ACK or spending.over_limit():
        return
    word = random.choice(ACKS)
    path = os.path.join(ACK_DIR, f"{profiles.PROFILES[config.PROFILE]['tts_voice']}-{ACKS.index(word)}.pcm")

    def run():
        print(f"  ack: {word}")
        recent[:] = [(t, line) for t, line in recent if time.time() - t < 30][-2:] + [(time.time(), word)]
        _speaking(1)
        try:
            if os.path.exists(path):
                with output() as out:
                    out.write(open(path, "rb").read())
            else:
                make_ack(path, word)  # silently, for next time: a fresh one is not checked yet
        finally:
            _speaking(-1)
    threading.Thread(target=run, daemon=True).start()


class _Silent:
    def write(self, data):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass


def make_ack(path, word, tries=3):
    # The voice model sometimes reads a short text and then improvises for 10 s: keep only a short take
    global output
    for _ in range(tries):
        kept, real = [], output
        output = lambda rate=24000: _Silent()
        try:
            _speak(word, keep=kept)
        finally:
            output = real
        pcm = b"".join(kept)
        if 0 < len(pcm) <= 2.5 * 24000 * 2:
            os.makedirs(ACK_DIR, exist_ok=True)
            with open(path, "wb") as f:
                f.write(pcm)
            return True
    return False


def _speak(text, keep=None):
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
                    pcm = base64.b64decode(audio["data"])
                    out.write(pcm)
                    if keep is not None:
                        keep.append(pcm)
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
