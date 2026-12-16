"""Wake word: between conversations, listen on the phone mic for her name (config.NAME). Runs on the Mac (local Whisper)."""
import re
import time

import numpy as np

import config
import conversation

MAX_SEGMENT = 6.0  # seconds: longer sounds (TV) are cut and checked in pieces
END_QUIET = 0.6    # seconds of quiet that end a spoken phrase


SINGERS = {"היא", "הוא", "אני", "את", "אתה", "הם", "הן"}  # "היא שרה" = "she sings", not her name


def has_name(text):
    # Her name in the first three words ("שרה, ...", "היי שרה ..."), not the verb after a pronoun
    words = re.findall(r"[א-ת]+", text)[:3]
    return any(w in config.WAKE_WORDS and (i == 0 or words[i - 1].removeprefix("ו") not in SINGERS) for i, w in enumerate(words))


def to_16k(chunks, rate):
    x = np.concatenate(chunks).astype(np.float32) / 32768
    return np.interp(np.arange(0, len(x), rate / 16000), np.arange(len(x)), x).astype(np.float32)


def phrases(busy):
    """Yields (chunks, rate) for each loud phrase; stops reading while busy() so a conversation owns the mic."""
    levels, chunks, quiet, before = [], [], 0.0, []
    for rate, data in conversation.mic_chunks():
        if busy():
            return
        level = conversation.speech_level(data, rate)
        levels = (levels + [level])[-100:]  # the last 10 s set the room's noise
        before = (before + [data])[-4:]      # 0.4 s kept, so the soft start of the name isn't cut
        threshold = max(config.SPEECH_LEVEL, np.percentile(levels, 20) * config.SPEECH_OVER_NOISE)
        if len(levels) < 10:
            continue  # first second: still learning the room's noise
        if level > threshold:
            if not chunks:
                chunks = before[:-1]
            chunks.append(data)
            quiet = 0.0
        elif chunks:
            chunks.append(data)
            quiet += conversation.CHUNK
        if chunks and (quiet >= END_QUIET or len(chunks) * conversation.CHUNK >= MAX_SEGMENT):
            yield chunks, rate
            chunks, quiet = [], 0.0


def listen(busy, on_wake):
    while True:
        try:
            import mlx_whisper  # loaded here: heavy, and only this thread needs it
            mlx_whisper.transcribe(np.zeros(16000, np.float32), path_or_hf_repo=config.WAKE_MODEL, language="he")  # warm up
            break
        except Exception as e:
            print(f"wake: model failed to load ({e}), retrying in 30 s")
            time.sleep(30)
    print(f"wake: listening for {config.NAME}")
    while True:
        if busy():
            time.sleep(0.5)
            continue
        try:
            for chunks, rate in phrases(busy):
                audio = to_16k(chunks, rate)
                text = mlx_whisper.transcribe(audio, path_or_hf_repo=config.WAKE_MODEL, language="he",
                                               initial_prompt=config.NAME)["text"]  # the hint makes it spell her name right
                if has_name(text):
                    # the hint also invents her name in noise; heard again without it = surely said
                    sure = has_name(mlx_whisper.transcribe(audio, path_or_hf_repo=config.WAKE_MODEL, language="he")["text"])
                    print(f"wake: {text.strip()}{' (sure)' if sure else ''}")
                    on_wake(conversation.to_wav(chunks, rate), sure)
        except Exception as e:
            print(f"wake: mic lost ({e}), retrying")
            time.sleep(2)


if __name__ == "__main__":
    assert has_name(" שרה, מה שע?") and has_name("שרה איפה משקפיים") and has_name("היי סרה")
    assert not has_name("היא שרה בבית") and not has_name("ואני שרה שיר") and not has_name("השר אמר היום") and not has_name("שרון הגיע") and not has_name("מה נשמע היום בחדשות")
    print("wake self-check ok")
