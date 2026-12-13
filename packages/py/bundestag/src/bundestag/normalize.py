"""Normalisierung von Abgeordneten-Namen für Abgleich und Suche.

Die Normform ist bewusst konservativ: Akademische Titel und Satzzeichen fallen weg,
Umlaute werden transliteriert, Leerzeichen eingeeinet. Vor- und Nachname werden nicht
vertauscht – ein abweichendes Format führt zu zwei Normformen, nicht zu einer stillen
Annahme. Die API meldet Mehrdeutigkeiten (gleiche Normform, verschiedene Personen),
statt still eine Person zu wählen.
"""

import re
import unicodedata

_TITLES = (
    "prof. dr.",
    "prof. dr",
    "prof.dr.",
    "dr. dr.",
    "dr. h.c.",
    "dr.h.c.",
    "prof.",
    "prof ",
    "dr.",
    "dr ",
)

_PREFIXES = ("von und zu ", "von dem ", "von der ", "von ", "zu ", "de ", "del ", "della ", "van ", "ter ")

_NOBLE_PARTICLES = frozenset({"von", "und", "zu", "de", "del", "della", "van", "der", "den", "ter", "y"})

_WHITESPACE = re.compile(r"\s+")
_TRAILING_NOISE = re.compile(r"^[\s,.\-]+|[\s,.\-]+$")


def _decompose(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(character for character in decomposed if not unicodedata.combining(character))


def normalize_name(raw: str) -> str:
    """Liefert die Normform eines Namens oder wirft ``ValueError`` bei leerer Eingabe."""
    if raw is None:
        raise ValueError("name is empty")
    text = raw.strip()
    if not text:
        raise ValueError("name is empty")
    text = _decompose(text).lower()
    text = text.replace("ß", "ss")
    for title in _TITLES:
        if text.startswith(title):
            text = text[len(title) :]
    text = text.replace("-", " ").replace(".", " ").replace(",", " ")
    text = _WHITESPACE.sub(" ", text)
    text = _TRAILING_NOISE.sub("", text)
    if not text:
        raise ValueError(f"name normalizes to empty: {raw!r}")
    return text


def name_variants(raw: str) -> list[str]:
    """Normform plus Varianten (Adelspartikel entfernt), ohne still zu wählen."""
    forms: list[str] = []
    base = normalize_name(raw)
    forms.append(base)
    for prefix in _PREFIXES:
        if base.startswith(prefix):
            forms.append(base[len(prefix) :])
            break
    tokens = [token for token in base.split(" ") if token not in _NOBLE_PARTICLES]
    if len(tokens) != len(base.split(" ")):
        forms.append(" ".join(tokens))
    unique: list[str] = []
    for form in forms:
        if form and form not in unique:
            unique.append(form)
    return unique
