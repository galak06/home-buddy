"""Times each step of one answer, without playing anything: python bench.py [runs]

Uses a Hebrew test phrase made by the Mac's `say`, so no one has to talk. Costs about $0.005 per run.
"""
import os
import subprocess
import sys
import tempfile
import time
import wave

import numpy as np

import config
import conversation
import voice

PHRASE = "שרה, מה השעה עכשיו?"


def test_audio():
    # (wav bytes for the talk model, 16 kHz floats for Whisper)
    path = os.path.join(tempfile.mkdtemp(), "q.wav")
    subprocess.run(["say", "-v", config.VOICE, "-o", path, "--data-format=LEI16@16000", PHRASE], check=True)
    with wave.open(path) as w:
        samples = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
    return open(path, "rb").read(), samples.astype(np.float32) / 32768


class Silent:
    # Stands in for the speaker: notes when the first sample arrives
    def __init__(self, *a, **k):
        self.first = None

    def write(self, data):
        if self.first is None:
            self.first = time.time()
            times["voice_first_audio"] = self.first - start

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass


def timed(name, fn):
    t = time.time()
    result = fn()
    times[name] = time.time() - t
    return result


if __name__ == "__main__":
    import mlx_whisper
    runs = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    wav, audio16 = test_audio()
    mlx_whisper.transcribe(np.zeros(16000, np.float32), path_or_hf_repo=config.WAKE_MODEL, language="he")  # warm up
    voice.output = lambda rate=24000: Silent()
    all_times = []
    for _ in range(runs):
        times = {"silence_wait": config.SILENCE_SECONDS}
        text = timed("wake_whisper_1", lambda: mlx_whisper.transcribe(
            audio16, path_or_hf_repo=config.WAKE_MODEL, language="he", initial_prompt=config.NAME)["text"])
        timed("wake_whisper_2", lambda: mlx_whisper.transcribe(audio16, path_or_hf_repo=config.WAKE_MODEL, language="he"))
        answer = timed("talk_model", lambda: conversation.reply([], wav))
        start = time.time()
        voice._speak(answer.get("reply") or "בסדר")
        times["voice_total"] = time.time() - start
        # the second Whisper pass runs while the talk model works, so it is not on the path
        total = sum(times[k] for k in ("silence_wait", "wake_whisper_1", "talk_model", "voice_first_audio"))
        times["until_first_sound"] = total
        print({k: round(v, 2) for k, v in times.items()}, "|", text.strip(), "->", answer.get("reply"))
        all_times.append(times)
    print("median:", {k: round(float(np.median([t[k] for t in all_times])), 2) for k in all_times[0]})
