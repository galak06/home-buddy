"""Wake word: between conversations, listen on the phone mic for her name (config.NAME). Runs on the Mac (local Whisper)."""
import re
import threading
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


def phrases(busy, guess=None):
    """Yields (chunks, rate, early) for each loud phrase; stops while busy() (a conversation records its own answer).
    early: guess(chunks, rate), started after EARLY_QUIET of quiet and still valid, or None."""
    levels, chunks, quiet, before, early = [], [], 0.0, [], None
    for rate, data in conversation.mic_chunks():
        if busy():
            return
        level = conversation.speech_level(data, rate)
        levels = (levels + [level])[-100:]  # the last 10 s set the room's noise
        before = (before + [data])[-4:]      # 0.4 s kept, so the soft start of the name isn't cut
        if len(levels) < 10:
            continue  # first second: still learning the room's noise
        if level > conversation.threshold(levels):
            if not chunks:
                chunks = before[:-1]
            chunks.append(data)
            quiet, early = 0.0, None  # they went on talking: an early guess heard only part
        elif chunks:
            chunks.append(data)
            quiet += conversation.CHUNK
            if guess and early is None and quiet >= config.EARLY_QUIET:
                early = (len(chunks), guess(list(chunks), rate))
        if chunks and (quiet >= END_QUIET or len(chunks) * conversation.CHUNK >= MAX_SEGMENT):
            yield (chunks[:early[0]], rate, early[1]) if early else (chunks, rate, None)
            chunks, quiet, early = [], 0.0, None


whisper_lock = threading.Lock()  # one Whisper at a time on the GPU
pending = []  # (wav, sure) of instructions said while she was busy, oldest first
MAX_PENDING = 3


def her_own_words(text, line):
    # The mic hears her voice too: a phrase mostly made of the words she was just saying is her, not a person
    words = [w for w in text.replace(",", " ").replace(".", " ").split() if len(w) > 1]
    return bool(words) and sum(w in line for w in words) >= 0.6 * len(words)


def name_only(text):
    # Nothing but her name: noise often turns into exactly this, a real request has more words
    words = [w for w in text.replace(",", " ").replace(".", " ").replace("?", " ").split()]
    return len(words) <= 1


def second_opinion(mlx_whisper, audio):
    # Starts the Whisper pass without the name hint in the background; the returned sure() gives its answer
    def run():
        with whisper_lock:
            return has_name(mlx_whisper.transcribe(audio, path_or_hf_repo=config.WAKE_MODEL, language="he")["text"])
    answer = conversation.later(run)
    return lambda: bool(answer())


def drain(busy, on_wake):
    # Once she is free, the waiting instructions are handled one by one, in the order they were said
    while True:
        time.sleep(0.3)
        if pending and not busy():
            on_wake(*pending.pop(0))


def listen(busy, on_wake, deaf=lambda: False):
    """busy(): she is talking or mid-conversation, so a heard name waits in line. deaf(): a conversation records itself."""
    threading.Thread(target=drain, args=(busy, on_wake), daemon=True).start()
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
        if deaf():
            time.sleep(0.2)
            continue
        try:
            def hinted(audio):
                with whisper_lock:  # the hint makes it spell her name right
                    return mlx_whisper.transcribe(audio, path_or_hf_repo=config.WAKE_MODEL, language="he",
                                                  initial_prompt=config.NAME)["text"]
            # Whisper starts after EARLY_QUIET of quiet, so the text is mostly ready when END_QUIET ends the phrase
            for chunks, rate, early in phrases(deaf, lambda c, r: conversation.later(lambda: hinted(to_16k(c, r)))):
                audio = to_16k(chunks, rate)
                text = early() if early else None
                if text is None:  # no early guess, or it failed
                    text = hinted(audio)
                if has_name(text):
                    # the hint also invents her name in noise; heard again without it = surely said.
                    # That second pass runs while the talk model already works: sure() waits for it only then.
                    sure = second_opinion(mlx_whisper, audio)
                    import voice
                    if any(her_own_words(text, line) for _, line in voice.recent):
                        continue  # her own voice, also the echo after she stopped
                    if name_only(text) and not sure():
                        continue  # just "שרה" that the second pass didn't hear: noise. Free here, a paid model call otherwise
                    if busy():
                        if len(pending) >= MAX_PENDING:
                            continue
                        print(f"wake: {text.strip()} (waits in line)")
                        pending.append((conversation.to_wav(chunks, rate), sure))
                        continue
                    print(f"wake: {text.strip()}")
                    on_wake(conversation.to_wav(chunks, rate), sure)
        except Exception as e:
            print(f"wake: mic lost ({e}), retrying")
            time.sleep(2)


if __name__ == "__main__":
    assert name_only(" שרה.") and name_only("שרה") and not name_only("שרה, מה השעה?")
    assert has_name(" שרה, מה שע?") and has_name("שרה איפה משקפיים") and has_name("היי סרה")
    assert not has_name("היא שרה בבית") and not has_name("ואני שרה שיר") and not has_name("השר אמר היום") and not has_name("שרון הגיע") and not has_name("מה נשמע היום בחדשות")
    assert her_own_words(" אני שרה, ואני כאן.", "היי, אני שרה, ואני כאן בשבילך")
    assert not her_own_words("שרה תוסיפי חלב", "היי, אני שרה, ואני כאן בשבילך")
    print("wake self-check ok")
