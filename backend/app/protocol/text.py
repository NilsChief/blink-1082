"""Turns ordinary text into characters the sign can show."""

import unicodedata

MAX_TEXT = 500

# The sign's extended characters, by code. It has no others.
EXTENDED = {
    char: code
    for start, chars in (
        (128, "ÇüéâäàåçêëèïîìÄÅÉæÆôöòûùÿÖÜ"),
        (156, "£¥"),
        (159, "ƒáíóúñÑªº¿°¡"),
        (172, "øØćĆčČđĐŠžŽßš"),
        (186, "ÁÀÃãÊÍÕõ€"),
    )
    for code, char in enumerate(chars, start)
}
# Symbols, in the order of codes 196 to 217. Several characters can mean the same symbol.
SYMBOLS = (
    "↑⬆", "↓⬇", "←⬅", "→➡", "🟡👾", "⛵", "⚽🏀", "☎📞", "♥❤", "🚗🚘", "♿", "🦏", "☕🍺",
    "📡", "©", "♂", "♀", "🍾", "💾", "🖨", "♪🎵", "∞♾",
)  # fmt: skip
EXTENDED |= {char: code for code, chars in enumerate(SYMBOLS, 196) for char in chars}

REPLACEMENTS = {
    "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
    "\u2013": "-", "\u2014": "-", "\u2212": "-", "\u2026": "...", "\u2022": "*",
    "\u00a0": " ", "\t": " ", "\r": " ", "\n": " ",
    "\u00d7": "x", "\u00f7": "/", "\u00ae": "(R)", "\u2122": "(TM)",
    # The sign draws a cent sign for code 5E and a half space for code 7E.
    "\u00a2": "^", "^": "?", "~": "-",
}  # fmt: skip
# For the five-high font, which has no extended characters.
PLAIN = {"\u00b0": " DEG", "\u20ac": "EUR ", "\u00a9": "(C)", "\u00a3": "GBP ", "\u1e9e": "SS"}
# Changes nobody would notice, so no warning is needed.
SILENT = set("\u2018\u2019\u201c\u201d\u2013\u2014\u2212\u2026\u00a0\u00a2\t\r\n")


def _convert(char: str, font: str) -> list[int]:
    if char in REPLACEMENTS:
        return [ord(c) for c in REPLACEMENTS[char]]
    last = "`" if font == "five" else "}"
    if " " <= char <= last:
        return [ord(char)]
    # The fancy font lacks code 159.
    if font != "five" and char in EXTENDED and (font, char) != ("fancy", "ƒ"):
        return [EXTENDED[char]]
    if font == "five" and char in PLAIN:
        return [ord(c) for c in PLAIN[char]]
    # Other accented letters become plain ones.
    plain = [ord(c) for c in unicodedata.normalize("NFKD", char) if " " <= c <= last]
    if plain:
        return plain
    # Marks that only modify another character, such as emoji variants, vanish.
    if unicodedata.category(char) in ("Mn", "Cf", "Me", "Cc"):
        return []
    return [ord("?")]


def to_sign_codes(text: str, font: str = "seven") -> tuple[list[int], list[str]]:
    """Return the text as sign character codes, plus a warning for each visible change."""
    codes, warnings, seen = [], [], set()
    text = unicodedata.normalize("NFC", text.replace("\r\n", "\n"))
    if font == "five":
        # This font has capitals only.
        text = text.upper()
    for char in text:
        new = _convert(char, font)
        codes += new
        # Every code above 127 is the character itself.
        same = new == [ord(char)] or any(code > 127 for code in new)
        if new and not same and char not in SILENT and char not in seen:
            seen.add(char)
            shown = "".join(map(chr, new)).strip()
            warnings.append(f"The sign can't show {char!r}, so it will show {shown!r}.")
    return codes, warnings


def encode(codes: list[int]) -> bytes:
    """Extended characters are sent as two bytes."""
    return b"".join(b"\x08" + bytes([c - 96]) if c > 127 else bytes([c]) for c in codes)
