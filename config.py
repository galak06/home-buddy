import os


def _env(name, default):
    # Settings of this home (phone address) live in .env, written by setup.sh, so config.py stays the same for everyone
    path = os.path.join(os.path.dirname(__file__), ".env")
    if os.path.exists(path):
        for line in open(path):
            if line.startswith(name + "="):
                return line.split("=", 1)[1].strip().strip('"')
    return os.environ.get(name, default)


# The room she lives in, in Hebrew without "ה" (מטבח, סלון, משרד); her lines say במטבח, המטבח...
ROOM = _env("ROOM", "מטבח")
PHONE = _env("PHONE_ADDRESS", "http://192.168.1.20:8080")  # IP Webcam app on the Android phone
CAMERA_URL = PHONE + "/video"

THRESHOLD = 0.5

VOICE = "Carmit (Enhanced)"  # macOS fallback voice
# Natural AI voice on OpenRouter (~1 s to start talking); falls back to VOICE if it fails
TTS_MODEL = "openai/gpt-audio-mini"
# Personality: seinfeld, savta, sports, butler or coach (see profiles.py)
PROFILE = "natural"
# Local spending cap: at this total spend (USD) it stops calling paid models
# and only uses the fixed phrases and the free Mac voice
SPEND_LIMIT_USD = 5

# Vision model on OpenRouter; it checks the real activity and writes what to say.
# Key: HOME_BUDDY_OPENROUTER_KEY in .env
VISION_MODEL = "anthropic/claude-haiku-5.5"

# Talking back: after a line is spoken it listens on the Mac mic and answers.
# Google's priority tier answers in 2-5 s; the default tier sometimes takes 10-50 s. About 1.8x the price.
TALK_PROVIDERS = ["google-vertex/global/priority", "google-vertex/global"]
TALK_MODEL = "google/gemini-3.8-flash"  # hears the audio and writes the reply; picked in an A/B for funnier lines
CONTEXT_MINUTES = 15  # a new conversation within this time continues the last one instead of starting fresh
ACK = False  # a short "אהה, רגע" before each answer; off by Gil's choice (it felt odd, 2026-12-17)
MAX_TURNS = 4  # answers per conversation; it ends sooner if they stop answering or say goodbye
LISTEN_SECONDS = 8  # how long to wait for someone to start talking
SILENCE_SECONDS = 0.8  # quiet that ends their answer
EARLY_QUIET = 0.3  # after this much quiet the work starts early; dropped if they go on talking
MAX_ANSWER_SECONDS = 12
MIC = "phone"  # "phone" = IP Webcam mic in the kitchen, "mac" = the Mac's built-in mic
PHONE_AUDIO_URL = PHONE + "/audio.wav"
# "1" = her voice plays from the phone (the Sara speaker app in android/), else from the Mac's speakers
PHONE_SPEAKER = _env("PHONE_SPEAKER", "") == "1"
PHONE_SPEAKER_PORT = 8081
DARK_LUX = 5  # under this (lux, from the phone app) the room is dark: she keeps quiet like at night
SPEECH_LEVEL = 60  # minimum voice-band loudness that counts as talking (quiet kitchen ~15-28, a voice 50-150)
SPEECH_OVER_NOISE = 3.0  # talking = this many times louder than the room noise; raise if it reacts to noise

# When she keeps quiet on her own (her name still works): night hours (from, to),
# and a pause after people ignore her opening line this many times in a row
QUIET_HOURS = (23, 7)
IGNORED_LIMIT = 2
IGNORED_PAUSE_SECONDS = 3600

# Don't speak again in the same zone for this long (also caps model calls)
COOLDOWN_SECONDS = 60
# Morning hours (from, to): she gives warm compliments and positive lines instead of teasing
MORNING = (5, 12)
# Her name: say it any time to start a conversation. Checked on the Mac by local Whisper, nothing is sent until she hears it
NAME = "שרה"
WAKE_WORDS = {"שרה", "סרה", "שרא", "סארה"}  # how Whisper may write her name
WAKE = True
WAKE_MODEL = "mlx-community/whisper-small-mlx"
# The profile's short sound before it talks (sounds/stings); off by Gil's choice
STING = False
# Always pixelated before upload: the family photos on the fridge door (x1, y1, x2, y2)
PRIVATE_AREAS = [(1150, 540, 1400, 1080)]
# When the model says no one is really doing anything, wait this long before asking it again
RECHECK_SECONDS = 20

# detect: what to look for (COCO names, default ["person"])
# action: "talk" = model line, then a conversation; "say" = model line only; "sound" = play the sound file
# box: floor area (x1, y1, x2, y2), drawn with pick_zones.py
# activity: what the model must see before speaking; phrase: fallback if the model fails
# The brown door (x1, y1, x2, y2): people's feet there; DOOR_NEAR px to its left is the kitchen side
DOOR_BOX = (1560, 600, 1920, 1080)
DOOR_NEAR = 400
DOOR_COOLDOWN = 60
# The wooden table with the stools (x1, y1, x2, y2): people's feet here = sitting at it.
# After someone sat `stay` s (a meal) and left `away` s ago, the vision model checks for dishes left on it.
TABLE_BOX = (0, 560, 670, 1080)  # tabletop and the stools
TABLE = {"stay": 180, "away": 30,
         "activity": "doing=true אם יש על השולחן (מסומן באדום) צלחות, כוסות או כלים, גם אם אין שם אף אחד עכשיו; "
                     "false אם הוא נקי. מי שאכל שם קם הרגע: בקש בהומור ובחביבות שיפנה אותם לכיור."}
DOOR = {
    "in": {"activity": "מישהו בדיוק נכנס הביתה מהדלת החומה (מסומנת באדום). ברך אותו שהגיע הביתה, לפי השעה.",
           "phrase": "ברוך הבא הביתה!"},
    "out": {"activity": "מישהו בדיוק יוצא מהבית דרך הדלת החומה (מסומנת באדום). תן תזכורת יציאה קצרה ומצחיקה: מפתחות, ארנק, גז, לפי מה שרואים. בבוקר: קודם איחול חם כמו 'שיהיה לך יום טוב', ואז התזכורת.",
            "phrase": "רגע! לקחת מפתחות?"},
}

ZONES = [
    # Anyone in the kitchen: the model sees what they are doing and starts a conversation
    {
        "name": "people",
        "action": "talk",
        "box": (0, 0, 1920, 1080),
        "dwell": 2,
        "cooldown": 30,
        "activity": f"יש אדם ב{ROOM} (כל פעולה נחשבת). פנה אליו בחום ובהומור לפי מה שהוא עושה עכשיו, ואם הוא עושה מטלה (שוטף כלים, מנקה, מבשל, מסדר) תן לו עידוד ופרגון מצחיק. אפשר לשאול שאלה קצרה. אל תתערב (doing=false) אם מישהו מדבר בטלפון, אנשים באמצע שיחה רצינית או ויכוח, מישהו נראה עצוב או בוכה, או מרוכז במשהו (קורא, עובד, צופה)",
        "phrase": f"היי, מה קורה ב{ROOM}?",
    },
    {
        "name": "pets",
        "action": "say",
        "detect": ["bird"],
        "box": (0, 0, 1920, 1080),  # anywhere in the kitchen
        "dwell": 3,
        "cooldown": 600,  # once every 10 minutes at most
        "activity": f"ציפור נמצאת ב{ROOM}. פנה אליה ישירות בחיבה ובהומור, לפי מה שהיא עושה",
        "phrase": "שלום חמוד",
    },
    {
        "name": "dog",
        "action": "sound",
        "detect": ["dog"],
        "box": (0, 0, 1920, 1080),
        "dwell": 1,
        "cooldown": 120,
        "sound": "sounds/meow.mp3",  # a cat sound for the dog; no model call
        "repeat": 3,  # three meows, Gil's ask
        "phrase": "מיאו! מיאו!",  # said instead until sounds/meow.mp3 exists
    },
    {
        "name": "cat",
        "action": "sound",
        "detect": ["cat"],
        "box": (0, 0, 1920, 1080),
        "dwell": 1,
        "cooldown": 120,
        "sound": "sounds/bark.mp3",  # a dog sound for the cat; no model call
        "phrase": "הב! הב הב!",  # said instead until sounds/bark.mp3 exists
    },
]
