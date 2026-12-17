"""One reader for the microphone: every 0.1 s chunk goes into one ordered queue, and every listener reads from it.

Before, the wake listener and the conversation each opened their own connection to the phone,
so a reconnect could lose the start of an answer. Now the connection stays open, nothing in
between is dropped, and each reader sees the chunks in the order they were heard.
"""
import collections
import threading
import time
import urllib.request

import numpy as np

import config

CHUNK = 0.1  # seconds per chunk
RATE = 16000  # the Mac mic's rate; the phone sends 44.1 kHz
KEEP = 600  # chunks kept (60 s), so a slow reader catches up instead of losing audio
QUIET_LIMIT = 10  # seconds with no audio before a reader is told the mic is lost

_queue = collections.deque(maxlen=KEEP)  # (number, rate, samples), oldest first
_next = 0  # number of the next chunk to arrive
_new = threading.Condition()
_started = False
last = {"time": 0.0, "level": 0.0}  # the newest chunk, for the portal's mic meter


def _source():
    # (rate, samples) for each chunk, from the phone (IP Webcam) or the Mac's mic
    if config.MIC == "phone":
        rate = 44100  # IP Webcam's audio.wav: 44.1 kHz mono 16-bit
        size = int(rate * CHUNK) * 2
        with urllib.request.urlopen(config.PHONE_AUDIO_URL, timeout=10) as resp:
            resp.read(44)  # wav header
            while True:
                data = resp.read(size)
                if len(data) < size:
                    return
                yield rate, np.frombuffer(data, dtype="<i2")
    else:
        import sounddevice as sd
        with sd.InputStream(samplerate=RATE, channels=1, dtype="int16") as stream:
            while True:
                data, _ = stream.read(int(RATE * CHUNK))
                yield RATE, data[:, 0].copy()


def push(rate, data):
    global _next
    last.update(time=time.time(), level=float(np.abs(data.astype(np.float32)).mean()))
    with _new:
        _queue.append((_next, rate, data))
        _next += 1
        _new.notify_all()


def _read_forever():
    while True:
        try:
            for rate, data in _source():
                push(rate, data)
        except Exception as e:
            print(f"mic: lost ({e}), reconnecting")
        time.sleep(2)


def start():
    global _started
    with _new:
        if _started:
            return
        _started = True
    threading.Thread(target=_read_forever, daemon=True).start()


def chunks():
    """Yields (rate, samples) in order, starting now. Raises OSError if the mic is silent for QUIET_LIMIT s."""
    start()
    with _new:
        want = _next
    while True:
        with _new:
            if not _new.wait_for(lambda: _next > want, timeout=QUIET_LIMIT):
                raise OSError("no audio from the mic")
            oldest = _queue[0][0]
            ready = [item for item in _queue if item[0] >= max(want, oldest)]
        for number, rate, data in ready:
            yield rate, data
            want = number + 1


if __name__ == "__main__":
    _started = True  # no real mic in the self-check: feed the queue by hand
    reader = chunks()
    push(1, np.array([1]))  # before the first next(): not seen, the reader starts "now"
    got = []
    threading.Timer(0.1, lambda: [push(1, np.array([i])) for i in (2, 3, 4)]).start()
    for _ in range(3):
        got.append(int(next(reader)[1][0]))
    assert got == [2, 3, 4], got
    print("mic self-check ok")
