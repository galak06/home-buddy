import base64
import subprocess
import time
import threading
import io
import wave

import numpy as np

import config
import mic
import memory
import profiles
import vision
import voice
import openrouter
import shopping
from config import ROOM

RATE = 16000
CHUNK = 0.1  # seconds per mic read

camera = None  # set by main: returns (latest frame, person boxes), so she sees the room while she talks


def system():
    p = profiles.PROFILES[config.PROFILE]
    return (
        f"{p['persona']} קוראים לך {config.NAME}, וכשאומרים '{config.NAME}' מדברים אלייך. את מדברת עם בני הבית בעברית, תמיד בלשון נקבה על עצמך. "
        f"יש לך מצלמה שרואה את ה{ROOM}: התמונה המצורפת היא מה שאת רואה עכשיו (פנים מטושטשות בכוונה). "
        "כששואלים מה את רואה, מה הם עושים או אוכלים, עני לפי התמונה. אל תגידי שאין לך עיניים. "
        "אם קראו לך בשם, תענה למה שביקשו, ואם רק קראו לך בלי בקשה, שאל בקצרה מה הם צריכים. "
        "אתה כבר אמרת להם משהו, ועכשיו הם עונים לך בקול. תקשיב טוב למה שאמרו ותתייחס לזה ממש. "
        f"הסגנון שלך: {p['replies']} "
        "אבל קודם כל תדברי כמו בן אדם אמיתי, חברה בבית: עני ישר ופשוט על מה ששאלו. "
        "הומור רק כשהוא בא לבד, לא בכל משפט; עדיף תשובה רגילה מבדיחה מאולצת. "
        "אל תמציאי ביטויים או דברים שלא נאמרו, ואל תחברי מילים ששמעת לבדיחה. "
        "קצר מאוד: משפט אחד, עד 8 מילים. עברית מדוברת וטבעית של ישראלים, לא תרגום. בלי אימוג'י, בלי להעליב באמת ובלי קללות. "
        "אל תסיים בשאלה, אלא אם באמת חסר לך משהו כדי לעזור. "
        "אם אנשים מדברים ביניהם ולא אלייך, החזר reply ריק ואל תתערב. "
        "אם בהקלטה יש רק רעש, שקט, טלוויזיה, רדיו או אנשים שמדברים ביניהם ולא עונים לך, החזר heard ריק. "
        "אם יש דיבור אבל לא הבנת, בקש בנחמדות שיחזרו. "
        "תמלל רק את ההקלטה הזו, לא משפטים מהשיחה הקודמת. סמן done רק אם הם נפרדים או מבקשים שתפסיק. "
        "אם מבקשים שתלכי לישון, שתשתקי או שלא תדברי עד שיקראו לך, סמן sleep ותגיד לילה טוב קצר. "
        "טיימר: אם מבקשים טיימר, החזר timer_seconds (מספר שניות) ו-timer_label (על מה, למשל פסטה) ואשר בקצרה. "
        "רשימת קניות: אם מבקשים להוסיף, החזר add_to_list (רשימת פריטים קצרים). אם שואלים מה ברשימה, הקרא אותה ב-reply. "
        "אם אומרים שקנו הכל או מבקשים למחוק את הרשימה, clear_list=true. "
        'ענה רק ב-JSON: {"heard": "מה שהם אמרו", "reply": "...", "done": true/false, "sleep": true/false, '
        '"timer_seconds": 0, "timer_label": "", "add_to_list": [], "clear_list": false}'
    )


def speak_and_wait(text):
    memory.add("עוזר", text)
    voice.speak(text)


def mic_chunks():
    # Yields (rate, 0.1 s of int16 samples) from the one shared, ordered mic queue (mic.py)
    return mic.chunks()


def speech_level(data, rate):
    # Loudness in the human-voice band only (300-3400 Hz): fridge hum, fan and TV bass don't count
    spectrum = np.fft.rfft(data.astype(np.float32))
    freqs = np.fft.rfftfreq(len(data), 1 / rate)
    spectrum[(freqs < 300) | (freqs > 3400)] = 0
    return np.abs(np.fft.irfft(spectrum, len(data))).mean()


def threshold(levels):
    # Speech must beat both a fixed floor and the room's noise (a low percentile of recent levels)
    return max(config.SPEECH_LEVEL, np.percentile(levels, 20) * config.SPEECH_OVER_NOISE)


listening = threading.Event()  # set while a conversation records an answer: it hears that speech itself


def later(fn):
    # Runs fn in the background; the returned getter waits for its answer (None if it failed)
    result = []
    t = threading.Thread(target=lambda: result.append(fn()), daemon=True)
    t.start()
    return lambda: t.join(30) or (result[0] if result else None)


def record(history=None):
    """(audio, early answer getter or None). With history, the talk model starts once EARLY_QUIET of
    quiet shows, so its answer is mostly ready when SILENCE_SECONDS confirms they stopped."""
    listening.set()
    try:
        return _record(history)
    finally:
        listening.clear()


def _record(history):
    # Wait up to LISTEN_SECONDS for speech, then stop after SILENCE_SECONDS of quiet.
    # Room noise (fridge, fan, TV) is a low percentile of all levels so far, re-judged every
    # chunk, so an answer that starts right away is still caught once a pause shows the noise.
    chunks, levels, heard, rate = [], [], False, RATE
    early, tries = None, 0  # (audio, answer getter) sent while they may still talk; at most 2 per answer
    for rate, data in mic_chunks():
        chunks.append(data)
        levels.append(speech_level(data, rate))
        loud = [level > threshold(levels) for level in levels]
        heard = any(loud)
        quiet = (len(loud) - 1 - max(i for i, x in enumerate(loud) if x)) * CHUNK if heard else 0
        elapsed = len(chunks) * CHUNK
        if quiet < config.EARLY_QUIET:
            early = None  # still talking: an early call heard only part of it
        elif history is not None and early is None and tries < 2:
            tries += 1
            wav = to_wav(chunks, rate)
            early = (wav, later(lambda: reply(list(history), wav)))
        if not heard and elapsed >= config.LISTEN_SECONDS:
            return None, None
        if heard and quiet >= config.SILENCE_SECONDS:
            break
        if elapsed >= config.MAX_ANSWER_SECONDS:
            break
    if not heard:
        return None, None
    return early or (to_wav(chunks, rate), None)


def to_wav(chunks, rate):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(np.concatenate(chunks).tobytes())
    return buf.getvalue()


def reply(history, audio):
    content = [
        {"type": "text", "text": vision.now_text() + "\n" + memory.prompt() + "\n" + shopping.prompt() + "\nהשיחה עד עכשיו:\n" + "\n".join(history)},
        {"type": "input_audio", "input_audio": {"data": base64.b64encode(audio).decode(), "format": "wav"}},
    ]
    frame, heads = camera() if camera else (None, [])
    if frame is not None:
        content.append({"type": "image_url", "image_url": {"url": vision.to_data_url(vision.blur_heads(frame, heads))}})
    body = {
        "model": config.TALK_MODEL,
        "messages": [{"role": "system", "content": system()}, {"role": "user", "content": content}],
        "max_tokens": 2000,
        "reasoning": {"effort": "low"},
        "response_format": {"type": "json_object"},
        # zero retention stays: order only picks among the providers that keep nothing
        "provider": {"zdr": True, "data_collection": "deny", "order": config.TALK_PROVIDERS},
    }
    return openrouter.chat_json(body)


timers = []  # (end time, label) of running timers, for the portal


def act(answer):
    # What the model asked for besides talking: a timer, the shopping list
    seconds = int(answer.get("timer_seconds") or 0)
    if 0 < seconds <= 6 * 3600:
        label = answer.get("timer_label") or ""
        # shortcut: timers live in memory only and are lost on a restart; fine for cooking times
        threading.Timer(seconds, ring, args=(label,)).start()
        timers.append((time.time() + seconds, label))
        print(f"  (timer {seconds} s: {label})")
    if answer.get("clear_list"):
        shopping.clear()
        print("  (shopping list cleared)")
    if answer.get("add_to_list"):
        shopping.add(answer["add_to_list"])
        print(f"  (shopping list: {shopping.items()})")


def ring(label):
    # A timer ended: a bell, then say it (even asleep: they asked for it)
    subprocess.run(["afplay", "/System/Library/Sounds/Glass.aiff"])
    voice.speak(f"הטיימר{' ל' + label if label else ''} נגמר!")


# Set when someone tells her to sleep: she says nothing on her own until her name is called
asleep = threading.Event()


ignored = 0  # her own opening lines in a row that got no answer
quiet_until = 0.0  # after IGNORED_LIMIT of them she keeps quiet until this time


def ignored_once(answered):
    global ignored, quiet_until
    ignored = 0 if answered else ignored + 1
    if ignored >= config.IGNORED_LIMIT:
        ignored, quiet_until = 0, time.time() + config.IGNORED_PAUSE_SECONDS
        print(f"  (ignored {config.IGNORED_LIMIT} times: quiet for {config.IGNORED_PAUSE_SECONDS // 60} min)")


last_talk = {"history": [], "ended": 0.0}  # the previous conversation, picked up again if it was recent


def talk(first_line, first_audio=None, must_hear=None, sure=None):
    # A conversation soon after the last one goes on from it, so "and what about tomorrow?" still makes sense
    recent = time.time() - last_talk["ended"] < config.CONTEXT_MINUTES * 60
    history = list(last_talk["history"][-20:]) if recent else []
    if history:
        history.append("(השיחה ממשיכה אחרי הפסקה קצרה)")
    said = sum(line.startswith("בן בית:") for line in history)
    try:
        _talk(history, first_line, first_audio, must_hear, sure)
    finally:
        if sum(line.startswith("בן בית:") for line in history) > said:  # only real exchanges, not noise or false wakes
            last_talk.update(history=history, ended=time.time())
            threading.Thread(target=_learn, daemon=True).start()


def _learn():
    try:
        memory.learn()  # only calls the model once enough new sentences came in
    except Exception as e:
        print(f"memory: learning failed ({e})")


def _talk(history, first_line, first_audio, must_hear, sure=None):
    # Say the opening line, then go back and forth until they stop answering.
    # With first_audio (someone called her by name), answer what they said instead of opening.
    if first_audio is None:
        history.append(f"עוזר: {first_line}")
        speak_and_wait(first_line)
    else:
        # neutral on purpose: "someone called you" made the model hear her name in plain noise (2 of 4 tries)
        history.append(f"(הקלטה מה{ROOM}. ייתכן שלא פנו אלייך בכלל: תמלל רק מה שבאמת נאמר)")
    for turn in range(config.MAX_TURNS):
        audio, guess = (first_audio, None) if turn == 0 and first_audio is not None else record(history)
        if audio is None:
            print("  (no answer)")
            if turn == 0 and first_audio is None:
                ignored_once(False)
            return
        # heard them: a short "אהה" now, the answer follows. On a wake only once the second local check
        # confirms her name, or every false wake (TV, noise) would say "אהה, רגע" into the room.
        if turn or sure is None:
            voice.ack()
        else:
            threading.Thread(target=lambda: sure() and voice.ack(), daemon=True).start()
        try:
            answer = (guess and guess()) or reply(history, audio)
        except Exception as e:  # a slow or broken model call must not end in silence
            print(f"  talk model failed ({e})")
            speak_and_wait("סליחה, נתקעתי לרגע. תגיד שוב?")
            return
        if not answer.get("heard", "").strip():
            print("  (only noise)")
            if turn == 0 and first_audio is None:
                ignored_once(False)
            return
        if turn == 0 and first_audio is None:
            ignored_once(True)
        if turn == 0 and must_hear and not must_hear(answer["heard"]):
            print(f"  (false wake: {answer['heard']})")  # the local check heard the name, the real model did not
            return
        if turn == 0 and first_audio is not None:
            global ignored, quiet_until
            ignored, quiet_until = 0, 0.0  # called by name: they want her, so the ignored pause ends
        if turn == 0 and first_audio is not None and asleep.is_set():
            asleep.clear()  # called by name: awake again
            print("  (awake)")
        print(f"  heard: {answer.get('heard')}")
        memory.add("בן בית", answer.get("heard"))
        print(f"  reply: {answer.get('reply')}")
        history += [f"בן בית: {answer.get('heard', '')}", f"עוזר: {answer.get('reply', '')}"]
        act(answer)
        if answer.get("reply"):
            speak_and_wait(answer["reply"])
        if not answer.get("reply", "").rstrip().endswith("?") and not answer.get("sleep"):
            return  # she answered and asked nothing back: done, no more listening for an answer
        if answer.get("sleep"):
            asleep.set()
            import wake
            wake.pending.clear()  # a queued "שרה, ..." must not wake her right back up
            print("  (asleep until someone calls her name)")
            return
        if answer.get("done"):
            return
