import re
from typing import Optional

BANGLA_UNICODE = re.compile(r"[\u0980-\u09FF]")

def detect_language(text: str, hint: Optional[str]) -> str:
    if hint in {"en", "bn", "mixed"}:
        return hint
    if BANGLA_UNICODE.search(text):
        return "bn"
    # Banglish heuristic
    if re.search(r"\b(ami|amar|taka|tk|din|kal|aj|wrong number|bhul|pathiyeci|পাঠিয়েছি)\b", text, re.I):
        return "mixed"
    return "en"

_BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")

def normalize_bangla_digits(text: str) -> str:
    return text.translate(_BN_DIGITS)
