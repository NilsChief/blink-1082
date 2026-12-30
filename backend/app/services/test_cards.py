"""Ready-made messages for comparing the sign with the manual and the preview."""

from dataclasses import dataclass, field

from ..protocol.commands import Picture, Text, message_commands, write_message
from ..protocol.styles import COLORS

HEART = Picture(
    9,
    7,
    "011000110"
    "111101111"
    "111111111"
    "011111110"
    "001111100"
    "000111000"
    "000010000",
)  # fmt: skip


@dataclass(frozen=True)
class Card:
    title: str
    look_for: str
    parts: list[Text | Picture] = field(default_factory=list)
    extra: bytes = b""

    def commands(self) -> list[bytes]:
        if self.extra:
            return [write_message(self.parts, speed=3) + self.extra]
        return message_commands(self.parts, "rotate", 3)


CARDS = {
    "fonts": Card(
        "Fonts and widths",
        "Seven kinds of lettering, each named in its own style. The last word flashes.",
        [
            Text("Normal  "),
            Text("Fancy  ", font="fancy"),
            Text("FIVE HIGH  ", font="five"),
            Text("Wide  ", width="wide"),
            Text("Double  ", width="double"),
            Text("Fancy double  ", font="fancy", width="double"),
            Text("Flash", flash=True),
        ],
    ),
    "colors": Card(
        "Colors",
        "Twelve color names, each in its own color. The last four mix several colors.",
        [Text(f"{name.replace('_', ' ').upper()}  ", color=name) for name in COLORS],
    ),
    "accents": Card(
        "Accents and signs",
        "The text: 72° café Ñandú Straße £5 €9. Wrong characters mean your sign lacks them.",
        [Text("72° café Ñandú Straße £5 €9")],
    ),
    "symbols": Card(
        "Symbols",
        "After the word Symbols, 22 small pictures such as arrows, a heart, a phone and a mug. "
        "Only some models have them.",
        [Text("Symbols: ")],
        b" ".join(b"\x08" + bytes([code]) for code in range(0x64, 0x7A)),
    ),
    "picture": Card(
        "Picture",
        "The word Picture between two red hearts.",
        [HEART, Text(" Picture "), HEART],
    ),
}
