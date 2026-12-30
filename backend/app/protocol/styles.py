"""Every color, font, width and effect the BetaBrite supports, with its code.

From the protocol manual: control codes (7.7.1.1), modes (7.9) and the table of what each
sign supports (7.9.4).
"""

from typing import Literal, get_args

Color = Literal[
    "red", "green", "amber", "dim_red", "dim_green", "brown", "orange", "yellow",
    "rainbow1", "rainbow2", "mix", "auto",
]  # fmt: skip
COLORS = dict(zip(get_args(Color), (b"\x1c%c" % c for c in b"123456789ABC"), strict=True))

Font = Literal["seven", "five", "fancy"]
FONTS: dict[str, bytes] = {"seven": b"\x1a3", "five": b"\x1a1", "fancy": b"\x1a5"}

Width = Literal["normal", "wide", "double"]
WIDTH_ON = {"normal": b"", "wide": b"\x12", "double": b"\x1d11"}
WIDTH_OFF = {"normal": b"", "wide": b"\x11", "double": b"\x1d10"}

Mode = Literal[
    "rotate", "compressed", "hold", "flash", "scroll", "auto",
    "roll_up", "roll_down", "roll_left", "roll_right", "roll_in", "roll_out",
    "wipe_up", "wipe_down", "wipe_left", "wipe_right", "wipe_in", "wipe_out",
    "twinkle", "sparkle", "snow", "interlock", "switch", "cycle", "spray", "starburst",
    "welcome", "slot_machine", "newsflash", "trumpet", "thank_you", "no_smoking",
    "dont_drink_drive", "animal", "fireworks", "car", "cherry_bomb",
]  # fmt: skip
MODES: dict[str, bytes] = dict(
    zip(
        get_args(Mode),
        (
            *b"a t b c m o".split(),
            *b"e f g h p q".split(),
            *b"i j k l r s".split(),
            *b"n0 n1 n2 n3 n4 n5 n6 n7".split(),
            *b"n8 n9 nA nB nS nU".split(),
            *b"nV nW nX nY nZ".split(),
        ),
        strict=True,
    )
)

SPEEDS = {1: b"\x15", 2: b"\x16", 3: b"\x17", 4: b"\x18", 5: b"\x19"}
FLASH_ON, FLASH_OFF = b"\x071", b"\x070"

Sound = Literal["long", "short"]
SOUNDS: dict[str, bytes] = {"long": b"E(0", "short": b"E(1"}
