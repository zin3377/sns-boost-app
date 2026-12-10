#!/usr/bin/env python3
"""사진 편집기 + 핵심 키워드 검수 6컷을 한 장으로 (deliverables/sns-auto-promo-v2/miniapp_v3_photo_editor.png)."""
import glob
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SRC = Path("/workspace/_photo_editor_final")
OUT = Path("/workspace/deliverables/sns-auto-promo-v2/miniapp_v3_photo_editor.png")

FONTS = ["/workspace/.fonts/NotoSansKR-Bold.otf", "/workspace/.fonts/NotoSansKR-Black.otf"] + \
    sorted(glob.glob("/workspace/.fonts/*.otf")) + sorted(glob.glob("/usr/share/fonts/**/*.ttf", recursive=True))


def font(size):
    for f in FONTS:
        try:
            return ImageFont.truetype(f, size)
        except Exception:
            continue
    return ImageFont.load_default()


# (파일, 위에서 잘라낼 위치, 번호, 제목, 설명)
PANELS = [
    ("1_entry.png", 700, "1", "사진 썸네일 연필 편집", "올린 사진마다 편집 버튼 · 편집 후 ‘편집’ 배지"),
    ("2_adjust.png", 40, "2", "보정 · 회전 · 확대 · 색감", "90° 회전 · 확대/위치 · 밝기 · 색감 4종"),
    ("3_sticker_text.png", 40, "3", "스티커 + 사진 위 글쓰기", "10종 배지 · 글자색·배경·크기 · 끌어서 이동"),
    ("4_card.png", 258, "4", "카드뉴스 10종에 그대로", "편집 결과가 카드·바로 공유·자동발행에 반영"),
    ("5_keyword.png", 330, "5", "핵심 키워드 · 꼭 넣을 문장", "메모 바로 아래 접이식 · 설정 A와 즉시 동기화"),
    ("6_channels.png", 690, "6", "다섯 채널 본문 모두에", "스레드 · 인스타 · 플레이스 · 블로그 · 이벤트"),
]

PAD = 26
TOP = 116
COL_W = 780
ROW_H = 840
CAP_H = 108
COLS, ROWS = 3, 2
W = PAD + COLS * (COL_W + PAD)
H = TOP + ROWS * (ROW_H + CAP_H + PAD)

canvas = Image.new("RGB", (W, H), "#FBF4E6")
d = ImageDraw.Draw(canvas)
d.text((PAD, 26), "SNS부스트 v3.2.3 · 원터치 사진 편집기 + 핵심 키워드 검수 (390×844 / Playwright)",
       font=font(33), fill="#1C1710")
d.text((PAD, 70), "콘솔 에러 0건 · 5채널 키워드 포함 확인 · 원본 복원 확인",
       font=font(24), fill="#867B68")

for i, (fn, off, num, title, desc) in enumerate(PANELS):
    img = Image.open(SRC / fn).convert("RGB")
    if img.width != COL_W:
        img = img.resize((COL_W, round(img.height * COL_W / img.width)))
    if img.height > ROW_H:
        img = img.crop((0, min(off, img.height - ROW_H), COL_W, min(off, img.height - ROW_H) + ROW_H))
    col, row = i % COLS, i // COLS
    x = PAD + col * (COL_W + PAD)
    y = TOP + row * (ROW_H + CAP_H + PAD)
    canvas.paste(img, (x, y))
    d.rectangle([x, y, x + COL_W - 1, y + img.height - 1], outline="#D8CBB0", width=2)
    cy = y + ROW_H + 14
    d.ellipse([x, cy, x + 44, cy + 44], fill="#DE3550")
    n = num
    tw = d.textlength(n, font=font(26))
    d.text((x + 22 - tw / 2, cy + 8), n, font=font(26), fill="#FFFFFF")
    d.text((x + 58, cy + 2), title, font=font(29), fill="#1C1710")
    d.text((x + 58, cy + 40), desc, font=font(22), fill="#6B6152")

OUT.parent.mkdir(parents=True, exist_ok=True)
canvas.save(OUT, quality=95)
print(OUT, canvas.size)
