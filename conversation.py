import base64
import io
import json
import subprocess
import urllib.request
import wave

import numpy as np
import sounddevice as sd

import config
import vision
import voice
from vision import KEY, URL

RATE = 16000
CHUNK = 0.1  # seconds per mic read

SYSTEM = (
    "אתה המטבח עצמו, קומיקאי בסגנון סיינפלד שמדבר עם בני הבית בעברית: קומדיה תצפיתית על דברים קטנים ויומיומיים, 'מה הקטע עם...', תמיהה מוגזמת על הרגלים קטנים (למה פותחים את המקרר שוב כאילו משהו השתנה, מי משאיר כפית אחת בכיור), יבש, שנון וקצת נוירוטי. "
    "אתה כבר אמרת להם משהו, ועכשיו הם עונים לך בקול. תקשיב טוב למה שאמרו ותתייחס לזה ממש. "
    "כללי הקומדיה: "
    "1. תצפית אחת ספציפית ומדויקת על משהו שהם אמרו, לא בדיחה כללית על אוכל. "
    "2. הפאנץ' בסוף, במילה האחרונה. אף פעם לא להסביר את הבדיחה. "
    "3. קצר: משפט או שניים, עד 25 מילים. ככל שקצר יותר, מצחיק יותר. "
    "4. מותר לחזור לבדיחה קודמת מהשיחה (callback), זה הכי מצחיק. "
    "5. אסור קלישאות: לא 'שאלה מצוינת', לא 'מנת שף', לא 'המקרר לא ישתנה'. בלי להעליב באמת ובלי קללות. "
    "6. עברית מדוברת וטבעית של ישראלים, לא תרגום. בלי אימוג'י. "
    "7. לפעמים סיים בשאלה קצרה כדי שימשיכו לדבר, אבל לא בכל פעם. "
    "אם בהקלטה יש רק רעש, שקט, טלוויזיה, רדיו או אנשים שמדברים ביניהם ולא עונים לך, החזר heard ריק. אם יש דיבור אבל לא הבנת, בקש בנחמדות שיחזרו. "
    "תמלל רק את ההקלטה הזו, לא משפטים מהשיחה הקודמת. סמן done רק אם הם נפרדים או מבקשים שתפסיק. "
    'ענה רק ב-JSON: {"heard": "מה שהם אמרו", "reply": "...", "done": true/false}'
)


def speak_and_wait(text):
    voice.speak(text)


def mic_chunks():
    # Yields (rate, 0.1 s of int16 samples) from the phone's mic (IP Webcam) or the Mac's mic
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
        with sd.InputStream(samplerate=RATE, channels=1, dtype="int16") as stream:
            while True:
                data, _ = stream.read(int(RATE * CHUNK))
                yield RATE, data[:, 0].copy()


def record():
    # Wait up to LISTEN_SECONDS for speech, then stop after SILENCE_SECONDS of quiet.
    chunks, heard, quiet, rate = [], False, 0.0, RATE
    for rate, data in mic_chunks():
        chunks.append(data)
        level = np.abs(data).mean()
        if len(chunks) <= 5:  # first 0.5 s sets the room's noise floor (fridge, fan, TV)
            floor = np.median([np.abs(c).mean() for c in chunks])
            continue
        if level > max(config.SPEECH_LEVEL, floor * config.SPEECH_OVER_NOISE):
            heard, quiet = True, 0.0
        else:
            quiet += CHUNK
        if not heard and len(chunks) * CHUNK >= config.LISTEN_SECONDS:
            return None
        if heard and quiet >= config.SILENCE_SECONDS:
            break
        if len(chunks) * CHUNK >= config.MAX_ANSWER_SECONDS:
            break
    if not heard:
        return None
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(np.concatenate(chunks).tobytes())
    return buf.getvalue()


def reply(history, audio):
    content = [
        {"type": "text", "text": vision.now_text() + "\nהשיחה עד עכשיו:\n" + "\n".join(history)},
        {"type": "input_audio", "input_audio": {"data": base64.b64encode(audio).decode(), "format": "wav"}},
    ]
    body = {
        "model": config.TALK_MODEL,
        "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": content}],
        "max_tokens": 2000,
        "reasoning": {"effort": "low"},
        "response_format": {"type": "json_object"},
    }
    req = urllib.request.Request(
        URL,
        data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        text = json.load(resp)["choices"][0]["message"]["content"] or "{}"
    text = text.strip().removeprefix("```json").removeprefix("```").removesuffix("```")
    return json.loads(text)


def talk(first_line):
    # Say the opening line, then go back and forth until they stop answering.
    history = [f"עוזר: {first_line}"]
    speak_and_wait(first_line)
    for _ in range(config.MAX_TURNS):
        audio = record()
        if audio is None:
            print("  (no answer)")
            return
        answer = reply(history, audio)
        if not answer.get("heard", "").strip():
            print("  (only noise)")
            return
        print(f"  heard: {answer.get('heard')}")
        print(f"  reply: {answer.get('reply')}")
        history += [f"בן בית: {answer.get('heard', '')}", f"עוזר: {answer.get('reply', '')}"]
        if answer.get("reply"):
            speak_and_wait(answer["reply"])
        if answer.get("done"):
            return
