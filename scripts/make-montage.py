#!/usr/bin/env python3
"""6가지 수정 검수 스크린샷을 한 장으로 합친다 (deliverables/sns-auto-promo-v2/miniapp_v3_2_6fixes.png)."""
import glob
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SRC = Path("/workspace/_ui_verify/final")
OUT = Path("/workspace/deliverables/sns-auto-promo-v2/miniapp_v3_2_6fixes.png")

FONTS = ["/workspace/.fonts/NotoSansKR-Bold.otf", "/workspace/.fonts/NotoSansKR-Black.otf"] + \
    sorted(glob.glob("/workspace/.fonts/*.otf")) + sorted(glob.glob("/usr/share/fonts/**/*.ttf", recursive=True))


def font(size):
    for f in FONTS:
        try:
            return ImageFont.truetype(f, size)
        except Exception:
            continue
    return ImageFont.load_default()


# (파일, 앵커, 번호, 제목, 설명)
PANELS = [
    ("1_bottom.png", "bottom", "1", "하단 메뉴 여백", "마지막 카드가 메뉴 위로 완전히 보임"),
    ("2_publish.png", "bottom", "2", "시연 발행 보기", "버튼·안내를 시연 톤(주황)으로 교체"),
    ("3_about.png", "top", "3", "이 앱에 대해", "문장 끊김 해소 · 말줄임 없음"),
    ("4_chips.png", "top", "4", "업종 칩 잘림", "오른쪽 페이드 + 18px 여백"),
    ("5_calendar.png", "top", "5", "캘린더 주간 라벨", "12월 7일(월)~13일(일) 편성표"),
    ("6_photo.png", "top", "6", "2단계 · 사진", "‘동영상 업로드는 준비 중’ 안내 추가"),
]

PAD = 26
TOP = 100
COL_W = 780        # 이미지 폭(2배 해상도 기준)
ROW_H = 800        # 패널 최대 높이
CAP_H = 100
COLS, ROWS = 3, 2
W = PAD + COLS * (COL_W + PAD)
H = TOP + ROWS * (ROW_H + CAP_H + PAD)

canvas = Image.new("RGB", (W, H), "#FBF4E6")
d = ImageDraw.Draw(canvas)
d.text((PAD, 28), "SNS부스트 v3.2 · 6가지 UI·문구 수정 검수 (390×844 / Playwright)", font=font(34), fill="#1C1710")

for i, (fn, anchor, num, title, desc) in enumerate(PANELS):
    img = Image.open(SRC / fn).convert("RGB")
    if img.width != COL_W:
        img = img.resize((COL_W, round(img.height * COL_W / img.width)))
    if img.height > ROW_H:
        top_cut = 0 if anchor == "top" else img.height - ROW_H
        img = img.crop((0, top_cut, COL_W, top_cut + ROW_H))
    col, row = i % COLS, i // COLS
    x = PAD + col * (COL_W + PAD)
    y = TOP + row * (ROW_H + CAP_H + PAD)
    canvas.paste(img, (x, y))
    d.rectangle([x, y, x + COL_W - 1, y + img.height - 1], outline="#D8CBB0", width=2)
    cy = y + ROW_H + 12
    d.ellipse([x, cy, x + 46, cy + 46], fill="#DE3550")
    d.text((x + 15, cy + 6), num, font=font(28), fill="#FFFFFF")
    d.text((x + 58, cy + 2), title, font=font(26), fill="#1C1710")
    d.text((x + 58, cy + 38), desc, font=font(21), fill="#6B6152")

OUT.parent.mkdir(parents=True, exist_ok=True)
canvas.save(OUT, optimize=True)
print(OUT, canvas.size)
