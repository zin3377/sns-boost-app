#!/usr/bin/env python3
"""SNS부스트 v3.2.6 검수 스크린샷 한 장 (390×844 · 320 · 1024 · 1280 / Playwright).

원본은 device_scale_factor=2 스크린샷이라, 필요한 영역만 잘라 440px 폭으로 줄여 붙인다.
자르기 좌표는 모두 2x 픽셀 기준.
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

SRC = Path("/workspace/_ui_verify/v326")
OUT = Path("/workspace/deliverables/sns-auto-promo-v2/miniapp_v3_2_6_check.png")
BOLD = "/workspace/.fonts/NotoSansKR-Bold.otf"


def font(size):
    try:
        return ImageFont.truetype(BOLD, size)
    except Exception:
        return ImageFont.load_default()


# (파일, (x0,y0,x1,y1) 2x 픽셀, 번호, 제목, 설명)
PANELS = [
    ("w390_first.png", (0, 0, 780, 1688), "1", "390 첫 화면 — 메모 제목",
     "‘오늘의 한 줄 메모’가 내비 위 79px · 입력칸 상단까지 보임"),
    ("w390_focus.png", (0, 600, 780, 1688), "2", "390 — 메모 입력칸 포커스",
     "누르면 scroll-padding으로 입력칸이 내비 위로 통째로"),
    ("w390_bottom_setup.png", (0, 700, 780, 1688), "3", "설정 탭 — 스크롤 끝",
     "탭 5개 모두 끝에서 내비에 가리는 요소 0건"),
    ("w320_first.png", (0, 0, 640, 1136), "4", "320 첫 화면",
     "좁은 폭에서도 간격·칩 페이드 유지 · 가로 넘침 없음"),
    ("w1280_first.png", (0, 300, 1300, 940), "5", "1280 — 넓은 화면 칩 페이드",
     "mask를 끄던 규칙 삭제 · 데스크톱에서도 우측 그라데이션"),
    ("w1024_first.png", (0, 1240, 1080, 1600), "6", "1024 — 메모 제목",
     "넓은 화면에서도 제목 줄이 내비에 닿지 않음 (14px 여유)"),
]

PAD = 26
GAP = 24
TOP = 112
COL_W = 440
CAP_H = 84
ROW_GAP = 34
COLS = 3


def cell(fn, box, num, title, desc):
    im = Image.open(SRC / fn).convert("RGB")
    box = (box[0], box[1], min(box[2], im.width), min(box[3], im.height))
    im = im.crop(box)
    im = im.resize((COL_W, round(im.height * COL_W / im.width)), Image.LANCZOS)
    return im


rows = [PANELS[i:i + COLS] for i in range(0, len(PANELS), COLS)]
prepared = [[(cell(*p), p[2], p[3], p[4]) for p in r] for r in rows]
# 캡션은 각 이미지 바로 아래에 붙이고, 줄 높이는 그 줄에서 가장 높은 칸에 맞춘다
CASE_GAP = 10

W = PAD + COLS * (COL_W + GAP)
H = TOP + sum(max(im.height for im, *_ in r) + CAP_H + ROW_GAP for r in prepared) + PAD
canvas = Image.new("RGB", (W, H), "#FBF4E6")
d = ImageDraw.Draw(canvas)
d.text((PAD, 24), "SNS부스트 v3.2.6 · 메모 입력칸 가림 · 넓은 화면 칩 페이드 검수",
       font=font(34), fill="#1C1710")
d.text((PAD, 70), "390×844 · 320×568 · 1024×800 · 1280×800 / 빈 localStorage 새 컨텍스트 · 콘솔 에러 0건 · v3.2.5 회귀 통과",
       font=font(19), fill="#867B68")

y = TOP
for r in prepared:
    row_h = max(im.height for im, *_ in r) + CAP_H + ROW_GAP
    for ci, (im, num, title, desc) in enumerate(r):
        x = PAD + ci * (COL_W + GAP)
        canvas.paste(im, (x, y))
        d.rectangle([x, y, x + COL_W - 1, y + im.height - 1], outline="#D8CBB0", width=2)
        cy = y + im.height + CASE_GAP
        tw = d.textlength(num, font=font(18))
        d.rounded_rectangle([x, cy, x + tw + 22, cy + 30], radius=8, fill="#DE3550")
        d.text((x + 11, cy + 4), num, font=font(18), fill="#FFFFFF")
        d.text((x + tw + 32, cy + 2), title, font=font(21), fill="#1C1710")
        d.text((x, cy + 38), desc, font=font(15), fill="#6B5F4C")
    y += row_h
OUT.parent.mkdir(parents=True, exist_ok=True)
canvas.save(OUT, optimize=True)
print(OUT, canvas.size)
