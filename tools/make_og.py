#!/usr/bin/env python3
"""Make the 1200x630 Open Graph image for Good Signal (pillow)."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent.parent / "docs" / "assets" / "og.png"
W, H = 1200, 630


def font(size, bold=False):
    cands = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans%s.ttf" % ("-Bold" if bold else ""),
        "/usr/share/fonts/truetype/liberation/LiberationSans%s.ttf" % ("-Bold" if bold else ""),
        "/usr/share/fonts/truetype/freefont/FreeSans%s.ttf" % ("Bold" if bold else ""),
    ]
    for c in cands:
        if Path(c).exists():
            return ImageFont.truetype(c, size)
    return ImageFont.load_default()


img = Image.new("RGB", (W, H), "#fbfaf6")
d = ImageDraw.Draw(img)
# soft gradient band
for y in range(H):
    t = y / H
    r = int(232 + (251 - 232) * t)
    g = int(248 + (250 - 248) * t)
    b = int(236 + (246 - 236) * t)
    d.line([(0, y), (W, y)], fill=(r, g, b))

# sun / pulse
d.ellipse([70, 64, 132, 126], fill="#16a34a")
d.ellipse([94, 88, 108, 102], fill="#4ade80")

f_brand = font(34, True)
f_h1 = font(86, True)
f_h2 = font(44, True)
f_small = font(26, False)
f_tag = font(24, True)

d.text((152, 70), "Good Signal", font=f_brand, fill="#0f281c")
d.text((70, 190), "Only the good news.", font=f_h1, fill="#12211a")
d.text((70, 292), "Every story, a real source.", font=f_h2, fill="#16a34a")
d.text((70, 372), "A self-refreshing feed of verified positive news.", font=f_small, fill="#3b4a42")
d.text((70, 406), "Five allow-listed newsrooms · bait filter · no duplicates.", font=f_small, fill="#3b4a42")
d.text((70, 440), "Rebuilt automatically every 3 hours on GitHub Pages.", font=f_small, fill="#3b4a42")

# badge
d.rounded_rectangle([70, 512, 560, 572], radius=30, fill="#12211a")
d.text((94, 527), "Built for poidh bounty #1627", font=f_tag, fill="#e8f0ea")
d.text((592, 527), "jonny898989.github.io/good-signal", font=f_tag, fill="#0f7038")

OUT.parent.mkdir(parents=True, exist_ok=True)
img.save(OUT, "PNG", optimize=True)
print("wrote", OUT, OUT.stat().st_size, "bytes")
