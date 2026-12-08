"""English-only validation for user scripts.

The model is English-only. Validation is intentionally conservative: clear
non-English input is rejected, while short English phrases and proper nouns
are never blocked just because a language classifier is uncertain.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass

from langdetect import DetectorFactory, LangDetectException, detect_langs

from ..config import MAX_TEXT_CHARS

DetectorFactory.seed = 0

# Scripts the English Chatterbox checkpoints do not support.
_UNSUPPORTED_SCRIPT_RANGES: list[tuple[int, int, str]] = [
    (0x0370, 0x03FF, "Greek"),
    (0x0400, 0x052F, "Cyrillic"),
    (0x0530, 0x058F, "Armenian"),
    (0x0590, 0x05FF, "Hebrew"),
    (0x0600, 0x06FF, "Arabic"),
    (0x0750, 0x077F, "Arabic"),
    (0x0900, 0x097F, "Devanagari"),
    (0x0980, 0x09FF, "Bengali"),
    (0x0A00, 0x0A7F, "Gurmukhi"),
    (0x0A80, 0x0AFF, "Gujarati"),
    (0x0B80, 0x0BFF, "Tamil"),
    (0x0C00, 0x0C7F, "Telugu"),
    (0x0C80, 0x0CFF, "Kannada"),
    (0x0D00, 0x0D7F, "Malayalam"),
    (0x0E00, 0x0E7F, "Thai"),
    (0x3040, 0x30FF, "Japanese"),
    (0x3400, 0x4DBF, "Chinese"),
    (0x4E00, 0x9FFF, "Chinese"),
    (0xAC00, 0xD7AF, "Korean"),
    (0x1100, 0x11FF, "Korean"),
    (0x10A0, 0x10FF, "Georgian"),
]

_LANGUAGE_NAMES = {
    "en": "English",
    "fr": "French",
    "es": "Spanish",
    "de": "German",
    "it": "Italian",
    "pt": "Portuguese",
    "nl": "Dutch",
    "sv": "Swedish",
    "da": "Danish",
    "no": "Norwegian",
    "fi": "Finnish",
    "pl": "Polish",
    "tr": "Turkish",
    "ro": "Romanian",
    "ca": "Catalan",
    "id": "Indonesian",
    "ms": "Malay",
    "tl": "Tagalog",
    "vi": "Vietnamese",
    "af": "Afrikaans",
}

# Distinctive function words. Only used as a second signal when the statistical
# detector is uncertain, so an English sentence containing a proper noun like
# "Los Angeles" is not rejected.
_FOREIGN_HINTS = {
    "fr": {
        "bonjour",
        "merci",
        "vous",
        "nous",
        "avec",
        "pour",
        "dans",
        "mais",
        "très",
        "suis",
        "cette",
        "être",
        "allez",
        "comment",
        "s'il",
        "plaît",
        "aujourd'hui",
    },
    "es": {
        "hola",
        "gracias",
        "usted",
        "nosotros",
        "usted",
        "está",
        "cómo",
        "pero",
        "muy",
        "bien",
        "estás",
        "quiero",
        "también",
        "porque",
        "ahora",
        "mañana",
    },
    "de": {
        "guten",
        "danke",
        "ihnen",
        "nicht",
        "auch",
        "wir",
        "sind",
        "eine",
        "einen",
        "dieser",
        "diese",
        "und",
        "ist",
        "ich",
        "du",
        "wie",
        "geht",
    },
    "it": {
        "ciao",
        "grazie",
        "come",
        "stai",
        "sono",
        "noi",
        "anche",
        "perché",
        "questo",
        "questa",
        "buongiorno",
        "molto",
        "bene",
        "dove",
    },
    "pt": {
        "olá",
        "obrigado",
        "obrigada",
        "você",
        "nós",
        "não",
        "muito",
        "está",
        "estou",
        "também",
        "porque",
        "agora",
        "manhã",
        "como",
    },
    "nl": {
        "hallo",
        "bedankt",
        "jij",
        "wij",
        "niet",
        "ook",
        "maar",
        "deze",
        "waar",
        "hoe",
        "goed",
        "ochtend",
    },
}

_ABBREVIATIONS = (
    "Mr.",
    "Mrs.",
    "Ms.",
    "Dr.",
    "Prof.",
    "Sr.",
    "Jr.",
    "vs.",
    "etc.",
    "e.g.",
    "i.e.",
    "St.",
    "No.",
)


@dataclass
class EnglishValidation:
    valid: bool
    language: str
    language_name: str
    confidence: float
    reason: str
    char_count: int
    word_count: int
    normalized_text: str

    def to_dict(self) -> dict[str, object]:
        data = asdict(self)
        data.pop("normalized_text", None)
        return data


def _unsupported_script(text: str) -> str | None:
    for char in text:
        if char in "\n\r\t":
            continue
        code = ord(char)
        for start, end, name in _UNSUPPORTED_SCRIPT_RANGES:
            if start <= code <= end:
                return name
    return None


def _clean_for_detection(text: str) -> str:
    text = re.sub(r"\[[A-Za-z]+\]", " ", text)
    text = re.sub(r"https?://\S+|www\.\S+", " ", text)
    text = re.sub(r"[*_#>`~]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _detection_sample(text: str, limit: int = 6_000) -> str:
    """Return a representative slice of a long script.

    ``langdetect`` slows down sharply on very long strings, which made the
    live validation loop feel sluggish after the character limit was raised.
    Sampling the start, middle, and end keeps detection fast while still
    catching an obviously non-English body.
    """
    if len(text) <= limit:
        return text
    head = text[: limit // 2]
    middle_start = max(0, len(text) // 2 - limit // 6)
    middle = text[middle_start : middle_start + limit // 3]
    tail = text[-limit // 6 :]
    return f"{head}\n{middle}\n{tail}"


def _foreign_hint_count(text: str) -> tuple[str, int]:
    tokens = re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿ']+", text.lower())
    counts: list[tuple[str, int]] = []
    for language, words in _FOREIGN_HINTS.items():
        counts.append((language, sum(1 for token in tokens if token in words)))
    return max(counts, key=lambda item: item[1]) if counts else ("en", 0)


def validate_english(text: str) -> EnglishValidation:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    normalized = re.sub(r"[ \t]+", " ", normalized)
    normalized = re.sub(r"\n{4,}", "\n\n\n", normalized).strip()

    char_count = len(normalized)
    word_count = len(re.findall(r"[A-Za-z0-9']+", normalized))

    if not normalized:
        return EnglishValidation(
            False, "unknown", "Unknown", 0.0, "Enter some English text first.",
            char_count, word_count, normalized
        )

    if char_count > MAX_TEXT_CHARS:
        return EnglishValidation(
            False,
            "en",
            "English",
            1.0,
            f"This script is {char_count:,} characters. The limit is {MAX_TEXT_CHARS:,} characters "
            "per generation; split it into parts.",
            char_count,
            word_count,
            normalized,
        )

    for char in normalized:
        if char in "\n\t":
            continue
        if unicodedata.category(char).startswith("C"):
            return EnglishValidation(
                False,
                "unknown",
                "Unknown",
                0.0,
                "The text contains unsupported control characters.",
                char_count,
                word_count,
                normalized,
            )

    script = _unsupported_script(normalized)
    if script:
        return EnglishValidation(
            False,
            "unknown",
            script,
            1.0,
            f"{script} characters were detected. This voice studio is English-only. "
            "Please enter English text using the Latin alphabet.",
            char_count,
            word_count,
            normalized,
        )

    if not re.search(r"[A-Za-z]", normalized):
        return EnglishValidation(
            False,
            "unknown",
            "Unknown",
            0.0,
            "The script needs English words. Numbers and punctuation alone cannot be narrated.",
            char_count,
            word_count,
            normalized,
        )

    cleaned = _clean_for_detection(normalized)
    detection_text = _detection_sample(cleaned)
    language = "en"
    confidence = 0.0
    try:
        candidates = detect_langs(detection_text)
        if candidates:
            best = candidates[0]
            language = best.lang
            confidence = float(best.prob)
    except LangDetectException:
        language = "en"
        confidence = 0.0

    hint_language, hint_count = _foreign_hint_count(cleaned)
    has_foreign_hints = hint_count >= 2 and hint_language != "en"
    clear_non_english = language != "en" and confidence >= 0.80
    # For short snippets, require a stronger statistical signal; for longer
    # scripts, a foreign classifier result plus foreign function words is enough.
    if clear_non_english or (has_foreign_hints and word_count >= 4):
        chosen = hint_language if has_foreign_hints else language
        name = _LANGUAGE_NAMES.get(chosen, chosen.upper())
        return EnglishValidation(
            False,
            chosen,
            name,
            round(confidence, 3),
            f"{name} was detected. This voice studio only generates English speech. "
            "Please rewrite the script in English.",
            char_count,
            word_count,
            normalized,
        )

    return EnglishValidation(
        True,
        "en",
        "English",
        round(max(confidence if language == "en" else 0.0, 0.75 if word_count < 5 else 0.85), 3),
        "English script ready.",
        char_count,
        word_count,
        normalized,
    )


def normalize_for_speech(text: str) -> str:
    """Normalize punctuation while keeping allowed paralinguistic tags."""
    text = text.replace("“", '"').replace("”", '"')
    text = text.replace("‘", "'").replace("’", "'")
    text = text.replace("—", " — ").replace("–", " – ")
    text = text.replace("…", "...")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def protect_abbreviations(text: str) -> tuple[str, dict[str, str]]:
    replacements: dict[str, str] = {}
    result = text
    for index, abbr in enumerate(_ABBREVIATIONS):
        if abbr in result:
            token = f"__ABBR{index}__"
            replacements[token] = abbr
            result = result.replace(abbr, token)
    return result, replacements


def restore_abbreviations(text: str, replacements: dict[str, str]) -> str:
    for token, abbr in replacements.items():
        text = text.replace(token, abbr)
    return text
