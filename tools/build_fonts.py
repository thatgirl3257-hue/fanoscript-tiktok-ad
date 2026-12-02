"""Build the bundled Readex Pro fonts in assets/fonts/.

Why this exists
---------------
``arabic-reshaper`` turns Arabic text into Unicode *presentation forms*
(U+FB50–U+FDFF, U+FE70–U+FEFF), and ``python-bidi`` orders them for display.
Modern fonts such as Readex Pro do not map those code points – they rely on
OpenType shaping instead – so Pillow would draw empty boxes.

This script:
1. takes the official Readex Pro variable font (Google Fonts, OFL),
2. creates static instances (ExtraLight / Light / Regular / Medium / SemiBold / Bold),
3. maps every Arabic presentation form to the glyph HarfBuzz itself picks
   for that letter in that position (isolated / initial / medial / final,
   plus the lam-alef ligatures).

Result: connected Arabic renders correctly with Pillow's BASIC layout on any
OS, while Latin letters and digits are untouched.

Usage (only needed to rebuild the fonts; they are already committed):
    pip install fonttools uharfbuzz
    python tools/build_fonts.py path/to/ReadexPro[HEXP,wght].ttf
The variable font can be downloaded from
https://github.com/google/fonts/tree/main/ofl/readexpro
"""
from __future__ import annotations

import sys
import unicodedata
from io import BytesIO
from pathlib import Path

import uharfbuzz as hb
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "assets" / "fonts"
WEIGHTS = {"ExtraLight": 200, "Light": 300, "Regular": 400, "Medium": 500, "SemiBold": 600, "Bold": 700}
TATWEEL = "\u0640"

FORM_CONTEXT = {
    "isolated": lambda s: s,
    "initial": lambda s: s + TATWEEL,
    "medial": lambda s: TATWEEL + s + TATWEEL,
    "final": lambda s: TATWEEL + s,
}


def presentation_forms():
    """Yield (codepoint, base_text, form) for Arabic presentation forms."""
    for cp in list(range(0xFB50, 0xFE00)) + list(range(0xFE70, 0xFF00)):
        ch = chr(cp)
        decomp = unicodedata.decomposition(ch)
        if not decomp or not decomp.startswith("<"):
            continue
        tag, *codes = decomp.split()
        form = tag.strip("<>")
        if form not in FORM_CONTEXT:
            continue
        yield cp, "".join(chr(int(c, 16)) for c in codes), form


def shaped_glyph(hb_font, text: str) -> int | None:
    """Glyph id HarfBuzz picks for the letter(s) in ``text`` (joiners around it)."""
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(hb_font, buf, {})
    # ignore the tatweel glyphs that give the letter its joining context
    gids = {i.codepoint for i in buf.glyph_infos if text[i.cluster] not in (TATWEEL,)}
    # exactly one real glyph expected (lam-alef shapes into one ligature glyph)
    if len(gids) != 1 or 0 in gids:
        return None
    return gids.pop()


def add_presentation_forms(font: TTFont) -> int:
    data = BytesIO()
    font.save(data)
    blob = hb.Blob(data.getvalue())
    hb_font = hb.Font(hb.Face(blob))
    order = font.getGlyphOrder()
    cmap = font.getBestCmap()

    mapping = {}
    for cp, base, form in presentation_forms():
        if cp in cmap or not all(ord(c) in cmap for c in base):
            continue
        text = FORM_CONTEXT[form](base)
        gid = shaped_glyph(hb_font, text)
        if gid is not None:
            mapping[cp] = order[gid]

    for table in font["cmap"].tables:
        if table.isUnicode():
            for cp, name in mapping.items():
                if table.format == 4 and cp > 0xFFFF:
                    continue
                table.cmap[cp] = name
    return len(mapping)


def build(variable_font: Path) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for style, weight in WEIGHTS.items():
        font = instantiateVariableFont(TTFont(str(variable_font)), {"wght": weight, "HEXP": 0})
        for rec in font["name"].names:
            if rec.nameID in (2, 17):
                rec.string = style
            elif rec.nameID == 4:
                rec.string = f"Readex Pro {style}"
            elif rec.nameID == 6:
                rec.string = f"ReadexPro-{style}"
        added = add_presentation_forms(font)
        out = OUT_DIR / f"ReadexPro-{style}.ttf"
        font.save(str(out))
        print(f"{out.relative_to(ROOT)}: +{added} Arabic presentation forms")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    build(Path(sys.argv[1]))
