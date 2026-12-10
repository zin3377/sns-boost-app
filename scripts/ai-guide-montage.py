#!/usr/bin/env python3
"""설정 탭 '무료 AI 키 1분 발급 안내' 접힘/펼침 두 장을 한 PNG로 합친다."""
import glob
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SRC = Path("/workspace/_ai_guide")
OUT = Path("/workspace/deliverables/sns-auto-promo-v2/miniapp_v3_ai_guide.png")

FONTS = ["/workspace/.fonts/NotoSansKR-Bold.otf", "/workspace/.fonts/NotoSansKR-Black.otf"] + \
    sorted(glob.glob("/workspace/.fonts/*.otf"))


def font(size):
    for f in FONTS:
        try:
            return ImageFont.truetype(f, size)
        except Exception:
            continue
    return ImageFont.load_default()


PANELS = [
    ("390_collapsed.png", "① 기본 — 한 줄로 접힘", "‘무료 AI 키 1분 발급 안내 · 1분’ 한 줄"),
    ("390_expanded.png", "② 눌러서 펼침 — 3단계 + 무료 키 받기", "3단계 안내 + ‘무료 키 받기 ↗’ 바로가기 버튼"),
]

PAD = 24
COL_W = 640
TOP = 104
CAP_H = 96
W = PAD + len(PANELS) * (COL_W + PAD)
canvas_h = None

imgs = []
for fn, title, desc in PANELS:
    im = Image.open(SRC / fn).convert("RGB")
    im = im.resize((COL_W, round(im.height * COL_W / im.width)), Image.LANCZOS)
    imgs.append(im)

H = TOP + imgs[0].height + CAP_H + PAD
canvas = Image.new("RGB", (W, H), "#FBF4E6")
d = ImageDraw.Draw(canvas)
d.text((PAD, 24), "SNS부스트 v3.2.4 · 설정 > B. AI 엔진 · Gemini", font=font(30), fill="#1C1710")
d.text((PAD, 64), "무료 Gemini API 키 1분 발급 안내 — 접힌 상태 / 펼친 상태 (390×844 · Playwright)",
       font=font(19), fill="#867B68")

for i, (im, (fn, title, desc)) in enumerate(zip(imgs, PANELS)):
    x = PAD + i * (COL_W + PAD)
    canvas.paste(im, (x, TOP))
    d.rectangle([x, TOP, x + COL_W - 1, TOP + im.height - 1], outline="#D8CBB0", width=2)
    cy = TOP + im.height + 14
    d.ellipse([x, cy, x + 40, cy + 40], fill="#DE3550")
    tw = d.textlength("1" if i == 0 else "2", font=font(22))
    d.text((x + 20 - tw / 2, cy + 7), "1" if i == 0 else "2", font=font(22), fill="#FFFFFF")
    d.text((x + 52, cy + 2), title, font=font(23), fill="#1C1710")
    d.text((x + 52, cy + 32), desc, font=font(16), fill="#867B68")

OUT.parent.mkdir(parents=True, exist_ok=True)
canvas.save(OUT, optimize=True)
print(OUT, canvas.size)
