"""Install the module as the standard mixed-case Wasm table."""

import sys
from pathlib import Path

from fontTools.ttLib import TTFont, newTable
from ui import install

font = TTFont("web/fonts/LuaUI.ttf", recalcTimestamp=False)
font["Wasm"] = newTable("Wasm")
font["Wasm"].data = Path(sys.argv[1]).read_bytes()
for mapping in font["cmap"].tables:
    if mapping.isUnicode():
        for row in range(3):
            for i in [0, 1, 2, *range(32, 127)]:
                if i in (34, 92):
                    continue
                tag = ["begin", "end", "pad"][i] if i < 3 else "2500" if i == 32 else f"{i:04X}"
                mapping.cmap[0xE100 + 128 * row + i] = f"line{row}.{tag}"
install(font)
font.save(sys.argv[2])
del font["Wasm"]
font.save(sys.argv[3])
