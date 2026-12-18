"""
Styled letters for the car details Content Manager shows
=========================================================

Content Manager draws every car's name, description and author in its own
font, and a car cannot change that font.  What a car CAN change are the
letters themselves: Unicode has whole alphabets that look like other fonts
(𝗕𝗼𝗹𝗱, 𝘐𝘵𝘢𝘭𝘪𝘤, 𝓢𝓬𝓻𝓲𝓹𝓽, 𝔉𝔯𝔞𝔨𝔱𝔲𝔯, 𝔻𝕠𝕦𝕓𝕝𝕖-𝕤𝕥𝕣𝕦𝕔𝕜, 𝙼𝚘𝚗𝚘, Ⓒⓘⓡⓒⓛⓔⓓ,
Ｆｕｌｌｗｉｄｔｈ, sᴍᴀʟʟ ᴄᴀᴘs).  Windows draws them with its fallback fonts
(Segoe UI Symbol, Cambria Math), so the new car's details show in that style
in Content Manager's car list, title and description.

stylize() turns plain text into a style; stylize_markup() leaves <br>,
[b]-style tags and links alone.  Letters a style has no version of stay as
they are.
"""

from __future__ import annotations

import re

# (A, a, 0) code points of each Mathematical Alphanumeric alphabet, and the
# letters that Unicode had already placed elsewhere (Letterlike Symbols)
_MATH = {
    "bold": (0x1D400, 0x1D41A, 0x1D7CE, {}),
    "italic": (0x1D434, 0x1D44E, None, {"h": 0x210E}),
    "bold_italic": (0x1D468, 0x1D482, 0x1D7CE, {}),
    "script": (0x1D49C, 0x1D4B6, None,
               {"B": 0x212C, "E": 0x2130, "F": 0x2131, "H": 0x210B, "I": 0x2110,
                "L": 0x2112, "M": 0x2133, "R": 0x211B, "e": 0x212F, "g": 0x210A,
                "o": 0x2134}),
    "bold_script": (0x1D4D0, 0x1D4EA, 0x1D7CE, {}),
    "fraktur": (0x1D504, 0x1D51E, None,
                {"C": 0x212D, "H": 0x210C, "I": 0x2111, "R": 0x211C, "Z": 0x2128}),
    "bold_fraktur": (0x1D56C, 0x1D586, 0x1D7CE, {}),
    "double": (0x1D538, 0x1D552, 0x1D7D8,
               {"C": 0x2102, "H": 0x210D, "N": 0x2115, "P": 0x2119, "Q": 0x211A,
                "R": 0x211D, "Z": 0x2124}),
    "sans": (0x1D5A0, 0x1D5BA, 0x1D7E2, {}),
    "sans_bold": (0x1D5D4, 0x1D5EE, 0x1D7EC, {}),
    "sans_italic": (0x1D608, 0x1D622, 0x1D7E2, {}),
    "sans_bold_italic": (0x1D63C, 0x1D656, 0x1D7EC, {}),
    "mono": (0x1D670, 0x1D68A, 0x1D7F6, {}),
}
_SMALL_CAPS = dict(zip("abcdefghijklmnopqrstuvwxyz", "ᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘǫʀsᴛᴜᴠᴡxʏᴢ"))

STYLES = (
    ("sans_bold", "Bold"), ("sans_bold_italic", "Bold italic"), ("bold", "Serif bold"),
    ("bold_italic", "Serif bold italic"), ("italic", "Serif italic"),
    ("sans_italic", "Italic"), ("script", "Script"), ("bold_script", "Bold script"),
    ("fraktur", "Fraktur"), ("bold_fraktur", "Bold fraktur"),
    ("double", "Double-struck"), ("mono", "Monospace"), ("circled", "Circled"),
    ("fullwidth", "Fullwidth"), ("small_caps", "Small caps"),
)
STYLE_LABELS = dict(STYLES)


def _char(ch: str, style: str) -> str:
    if style in _MATH:
        upper, lower, digit, special = _MATH[style]
        if ch in special:
            return chr(special[ch])
        if "A" <= ch <= "Z":
            return chr(upper + ord(ch) - 65)
        if "a" <= ch <= "z":
            return chr(lower + ord(ch) - 97)
        if digit is not None and "0" <= ch <= "9":
            return chr(digit + ord(ch) - 48)
        return ch
    if style == "circled":
        if "A" <= ch <= "Z":
            return chr(0x24B6 + ord(ch) - 65)
        if "a" <= ch <= "z":
            return chr(0x24D0 + ord(ch) - 97)
        if ch == "0":
            return "⓪"
        if "1" <= ch <= "9":
            return chr(0x2460 + ord(ch) - 49)
        return ch
    if style == "fullwidth":
        if "!" <= ch <= "~":
            return chr(ord(ch) + 0xFEE0)
        if ch == " ":
            return "　"
        return ch
    if style == "small_caps":
        return _SMALL_CAPS.get(ch.lower(), ch) if ch.isalpha() and ch.isascii() else ch
    return ch


def stylize(text: str, style: str) -> str:
    """`text` with every A-Z, a-z and 0-9 in `style`."""
    return "".join(_char(c, style) for c in str(text))


_KEEP = re.compile(r"(<[^>]*>|\[[^\]]*\]|https?://\S+|www\.\S+)")


def stylize_markup(text: str, style: str) -> str:
    """stylize(), but <br> and other tags, [b]-style codes and links stay as
    they are, so Content Manager still reads them."""
    parts = _KEEP.split(str(text))
    return "".join(p if i % 2 else stylize(p, style) for i, p in enumerate(parts))


def plain(text: str) -> str:
    """Back from any style to plain letters (for names, searches, logs)."""
    back = {}
    for style, _label in STYLES:
        for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789":
            s = _char(c, style)
            if s != c and not s.isascii():     # small caps keeps a plain "s" and "x"
                back.setdefault(s, c)
    return "".join(back.get(c, c) for c in str(text))
