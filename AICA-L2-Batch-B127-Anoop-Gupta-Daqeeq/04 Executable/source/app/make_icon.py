"""Draws the app icon (original design): invoice sheet + verification badge."""
from PIL import Image, ImageDraw, ImageFilter

S = 1024
def lerp(a, b, t): return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))

def icon():
    # gradient background
    grad = Image.new("RGB", (S, S))
    top, bot = (11, 37, 69), (19, 168, 158)
    px = grad.load()
    for y in range(S):
        for x in range(0, S, 4):
            c = lerp(top, bot, (x + y) / (2 * S))
            for k in range(4):
                if x + k < S: px[x + k, y] = c
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle([24, 24, S - 24, S - 24], radius=210, fill=255)
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    img.paste(grad, (0, 0), mask)

    # soft shadow for the sheet
    sh = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([262, 196, 742, 846], radius=56, fill=(0, 0, 0, 110))
    sh = sh.filter(ImageFilter.GaussianBlur(28))
    img = Image.alpha_composite(img, sh)

    d = ImageDraw.Draw(img)
    # invoice sheet with folded corner
    x0, y0, x1, y1, fold = 240, 170, 720, 820, 130
    d.polygon([(x0 + 50, y0), (x1 - fold, y0), (x1, y0 + fold), (x1, y1 - 50), (x1 - 50, y1),
               (x0 + 50, y1), (x0, y1 - 50), (x0, y0 + 50)], fill=(255, 255, 255))
    d.rounded_rectangle([x0, y0, x0 + 120, y0 + 120], radius=50, fill=(255, 255, 255))
    d.rounded_rectangle([x0, y1 - 120, x0 + 120, y1], radius=50, fill=(255, 255, 255))
    d.rounded_rectangle([x1 - 120, y1 - 120, x1, y1], radius=50, fill=(255, 255, 255))
    d.polygon([(x1 - fold, y0), (x1 - fold, y0 + fold - 20), (x1 - fold + 20, y0 + fold), (x1, y0 + fold)], fill=(203, 220, 232))
    # header band and text lines
    d.rounded_rectangle([x0 + 70, y0 + 80, x0 + 300, y0 + 128], radius=24, fill=(11, 37, 69))
    for i, w in enumerate([330, 380, 290, 360, 240]):
        yy = y0 + 200 + i * 78
        d.rounded_rectangle([x0 + 70, yy, x0 + 70 + w, yy + 30], radius=15, fill=(196, 210, 222))
    # verification badge
    cx, cy, r = 700, 760, 190
    ring = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(ring).ellipse([cx - r - 10, cy - r - 10, cx + r + 10, cy + r + 10], fill=(0, 0, 0, 90))
    img = Image.alpha_composite(img, ring.filter(ImageFilter.GaussianBlur(14)))
    d = ImageDraw.Draw(img)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 255, 255))
    d.ellipse([cx - r + 22, cy - r + 22, cx + r - 22, cy + r - 22], fill=(242, 169, 0))
    d.line([(cx - 82, cy + 4), (cx - 22, cy + 66), (cx + 92, cy - 62)], fill=(255, 255, 255), width=46, joint="curve")
    for p in [(cx - 82, cy + 4), (cx - 22, cy + 66), (cx + 92, cy - 62)]:
        d.ellipse([p[0] - 23, p[1] - 23, p[0] + 23, p[1] + 23], fill=(255, 255, 255))
    return img

img = icon()
img.save("assets/app_icon.png")
img.resize((256, 256), Image.LANCZOS).save("assets/app_icon_256.png")
img.save("assets/app_icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("icon written")
