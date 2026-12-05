# OpenTally © 2026 CA Chetan Gupta. All rights reserved. See LICENSE.
"""Raw tour screenshots par numbered callouts aur legend banata hai (docs/screenshots/)."""
import json
import pathlib

from PIL import Image, ImageDraw, ImageFont

RAW = pathlib.Path("docs/screenshots/raw")
OUT = RAW.parent
ACCENT = (214, 40, 40)
INK = (20, 30, 50)


def font(size, bold=False):
    return ImageFont.truetype("C:/Windows/Fonts/" + ("arialbd.ttf" if bold else "arial.ttf"), size)


def badge(draw, x, y, number):
    draw.ellipse([x - 15, y - 15, x + 15, y + 15], fill=ACCENT, outline="white", width=2)
    draw.text((x, y), str(number), font=font(18, True), fill="white", anchor="mm")


def annotate(path):
    layout = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
    shot = Image.open(path).convert("RGB")
    scale = shot.width / layout["width"]
    marks = layout["marks"]
    legend = 24 + 34 * len(marks)
    canvas = Image.new("RGB", (shot.width, shot.height + legend), "white")
    canvas.paste(shot, (0, 0))
    draw = ImageDraw.Draw(canvas)
    for number, mark in enumerate(marks, 1):
        left, top = mark["x"] * scale, mark["y"] * scale
        right, bottom = left + mark["w"] * scale, top + mark["h"] * scale
        box = [max(left - 3, 1), max(top - 3, 1), min(right + 3, shot.width - 2), min(bottom + 3, shot.height - 2)]
        draw.rectangle(box, outline=ACCENT, width=3)
        badge(draw, min(max(box[0], 17), shot.width - 17), min(max(box[1], 17), shot.height - 17), number)
        y = shot.height + 28 + 34 * (number - 1)
        badge(draw, 30, y, number)
        draw.text((56, y), mark["label"], font=font(20), fill=INK, anchor="lm")
    draw.line([0, shot.height, shot.width, shot.height], fill=INK, width=2)
    canvas.save(OUT / path.name, optimize=True)
    print(path.name, len(marks), "marks")


if __name__ == "__main__":
    for png in sorted(RAW.glob("*.png")):
        annotate(png)
