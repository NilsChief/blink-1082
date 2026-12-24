"""Turns ordinary text into characters the sign can show."""

import unicodedata

COLORS = {
    "red": b"\x1c1",
    "green": b"\x1c2",
    "amber": b"\x1c3",
    "dim_red": b"\x1c4",
    "dim_green": b"\x1c5",
    "brown": b"\x1c6",
    "orange": b"\x1c7",
    "yellow": b"\x1c8",
}
MODES = {"rotate": b"a", "hold": b"b", "flash": b"c"}
SPEEDS = {1: b"\x15", 2: b"\x16", 3: b"\x17", 4: b"\x18", 5: b"\x19"}

MAX_TEXT = 500

REPLACEMENTS = {
    "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
    "\u2013": "-", "\u2014": "-", "\u2212": "-", "\u2026": "...", "\u2022": "*",
    "\u00a0": " ", "\t": " ", "\r": " ", "\n": " ",
    "\u00b0": " deg", "\u00d7": "x", "\u00f7": "/", "\u00df": "ss",
    "\u20ac": "EUR ", "\u00a3": "GBP ", "\u00a9": "(c)", "\u00ae": "(R)", "\u2122": "(TM)",
    # The sign draws a cent sign for code 5E and a half space for code 7E.
    "\u00a2": "^", "^": "?", "~": "-",
}  # fmt: skip
# Changes nobody would notice, so no warning is needed.
SILENT = set("\u2018\u2019\u201c\u201d\u2013\u2014\u2212\u2026\u00a0\u00a2\t\r\n")


def _convert(char: str) -> str:
    if char in REPLACEMENTS:
        return REPLACEMENTS[char]
    if " " <= char <= "}":
        return char
    # Accented letters become plain ones, such as e for an accented e.
    plain = "".join(c for c in unicodedata.normalize("NFKD", char) if " " <= c <= "}")
    if plain:
        return plain
    # Marks that only modify another character, such as emoji variants, vanish.
    if unicodedata.category(char) in ("Mn", "Cf", "Me", "Cc"):
        return ""
    return "?"


def to_sign_text(text: str) -> tuple[bytes, list[str]]:
    """Return the text as sign characters, plus a warning for each visible change."""
    out, warnings, seen = [], [], set()
    for char in text.replace("\r\n", "\n"):
        new = _convert(char)
        out.append(new)
        if new and new != char and char not in SILENT and char not in seen:
            seen.add(char)
            warnings.append(f"The sign can't show {char!r}, so it will show {new.strip()!r}.")
    return "".join(out).encode("ascii"), warnings
