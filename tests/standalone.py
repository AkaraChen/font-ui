"""Shape stdin verbatim in a fresh process. No Lua runtime, program or DOM."""

import hashlib
import json
import sys
from pathlib import Path

import uharfbuzz as hb
from PIL import Image, ImageDraw, ImageFont

path = Path("web/fonts/LuaUI.ttf")
data = path.read_bytes()
source = sys.stdin.read()
font = hb.Font(hb.Face(data))
raster = ImageFont.truetype(str(path), 24, layout_engine=ImageFont.Layout.RAQM)
out = Path("test-results")
out.mkdir(exist_ok=True)
result = {"sha256": hashlib.sha256(data).hexdigest(), "input": source}
for name, features in [("default", {}), ("off", {"liga": False}), ("source", {"calt": False})]:
    buffer = hb.Buffer()
    buffer.add_str(source)
    buffer.guess_segment_properties()
    hb.shape(font, buffer, features)
    result[name] = [
        [g.cluster, font.glyph_to_string(g.codepoint), p.x_advance, p.x_offset, p.y_offset]
        for g, p in zip(buffer.glyph_infos, buffer.glyph_positions)
    ]
    if name != "source":
        image = Image.new("RGB", (320, 250), "white")
        ImageDraw.Draw(image).text(
            (18, 0),
            source,
            font=raster,
            features=["-liga"] if features else None,
            embedded_color=True,
        )
        image.save(out / f"standalone-{name}.png")
print(json.dumps(result, indent=2))
