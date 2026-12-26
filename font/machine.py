"""Shared glyph vocabulary and OpenType lookup builder for Lua UI."""

from pathlib import Path
from string import ascii_letters

from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parents[1]
FONTS = ROOT / "web/fonts"
ASCII = "".join(map(chr, range(32, 127)))
LETTERS = ascii_letters + "_"
BODY = ASCII.replace('"', "").replace("\\", "")


def group(items):
    return "[" + " ".join(items) + "]"


def text(c):
    return "space" if c == " " else f"u{ord(c):04X}"


def key(c):
    return "k" + str(ord(c))


def tile(c):
    return "action." + ("2500" if c == " " else f"{ord(c):04X}")


class Machine:
    def __init__(self):
        self.hidden = {}
        self.defs = []
        self.features = {}

    def mark(self, name):
        self.hidden[name] = None
        return name

    def array(self, name, size):
        return [self.mark(f"{name}{i}") for i in range(size)]

    def lookup(self, name, rules, visible=None, feature="calt"):
        flag = ""
        if visible:
            self.defs.append(f"@see{name} = {group(visible)};")
            flag = f"lookupflag UseMarkFilteringSet @see{name};"
        self.defs.append(f"lookup {name} {{ {flag}\n" + "\n".join(rules) + f"\n}} {name};")
        if feature:
            self.run(name, feature)

    def run(self, name, feature="calt"):
        self.features.setdefault(feature, []).append(f"lookup {name};")

    def make(self):
        font = instantiateVariableFont(
            TTFont(FONTS / "PortableUI.ttf", recalcTimestamp=False), {"PADX": 0}
        )
        del font["GSUB"]
        from column import artwork

        artwork(font)
        from loadfile import SPACE

        for c in SPACE:
            glyph = text(c)
            font["glyf"][glyph] = TTGlyphPen(None).glyph()
            font["hmtx"][glyph] = (0, 0)
            for table in font["cmap"].tables:
                if table.isUnicode():
                    table.cmap[ord(c)] = glyph
        for name in self.hidden:
            assert name not in font["glyf"], name
            font["glyf"][name] = TTGlyphPen(None).glyph()
            font["hmtx"][name] = (0, 0)
        font.setGlyphOrder(font["glyf"].glyphOrder)
        code = [
            "languagesystem DFLT dflt;",
            "languagesystem latn dflt;",
            f"table GDEF {{ GlyphClassDef , , {group(self.hidden)}, ; }} GDEF;",
        ] + self.defs
        for tag, rules in self.features.items():
            code.append(f"feature {tag} {{ " + " ".join(rules) + f" }} {tag};")
        addOpenTypeFeaturesFromString(font, "\n".join(code))
        for i, value in [(1, "Lua UI"), (4, "Lua UI Regular"), (6, "LuaUI-Regular")]:
            font["name"].setName(value, i, 3, 1, 0x409)
        font.recalcTimestamp = False
        for ext in ["ttf", "woff2"]:
            font.flavor = None if ext == "ttf" else ext
            font.save(FONTS / ("LuaUI." + ext))
