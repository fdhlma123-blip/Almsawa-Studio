"""Arabic normalization for matching script words against ASR (Whisper) words.
Matching only: display text always comes from the script, never from ASR."""
import re

_TASHKEEL = re.compile("[\u064B-\u065F\u0670\u06D6-\u06ED\u0640]")  # harakat, tatweel
_PUNCT = re.compile(r"[^\w\u0600-\u06FF]+|[\u060C\u061B\u061F\u066A-\u066D\u06D4]+", re.UNICODE)
_MAP = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ة": "ه", "ؤ": "و", "ئ": "ي"})
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def normalize(word: str) -> str:
    w = _TASHKEEL.sub("", word)
    w = w.translate(_MAP).translate(_DIGITS).lower()
    return _PUNCT.sub("", w)


def tokenize(text: str):
    return [t for t in text.split() if normalize(t)]
