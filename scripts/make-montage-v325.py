#!/usr/bin/env python3
"""SNS부스트 v3.2.5 · 외부 검수 P0·P1·P2 검수 스크린샷 한 장 (390×844 / 320, Playwright)."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

SRC = Path("/workspace/_ui_verify/v325")
OUT = Path("/workspace/deliverables/sns-auto-promo-v2/miniapp_v3_2_5_polish.png")
BOLD = "/workspace/.fonts/NotoSansKR-Bold.otf"


def font(size):
    try:
        return ImageFont.truetype(BOLD, size)
    except Exception:
        return ImageFont.load_default()


# (파일, 앵커, 번호, 제목, 설명)
PANELS = [
    ("4_cal_week.png", "bottom", "P0-3 · P1-5", "주간 · 시연 발행 + 메모 기반 문구",
     "업종·메모에서 뽑은 일정 · 연동 전에는 ‘시연 발행’"),
    ("5_cal_month.png", "top", "P1-4", "월간 · 이번 달 자동 채우기",
     "탭에 따라 버튼 이름과 채우는 범위가 바뀜"),
    ("8_bottom.png", "bottom", "P0-1 · P1-7", "하단 여백 · 토스트 위치",
     "탭 5개 모두 스크롤 끝 56px 여유 · 토스트는 내비 바로 위"),
    ("1_chips.png", "top", "P1-6", "업종 칩 우측 페이드",
     "잘린 칩 대신 56px 그라데이션 — 가로 스크롤 힌트"),
    ("2_kp.png", "top", "P0-2", "핵심 키워드 빈 상태",
     "빈 localStorage 새 컨텍스트 · 기본값 '' · 빈 안내"),
    ("3_video.png", "top", "P2-9", "동영상 안내 사유",
     "‘웹앱 용량·변환 지원 준비 중’ 덧붙임"),
    ("6_chat.png", "top", "P2-8", "비서 예시 질문 카드 4개",
     "첫 질문 전까지 · 누르면 그대로 전송"),
    ("7_sns.png", "top", "P2-10", "SNS 연결 버튼 아래 1줄",
     "서버 주소 저장 후 연결할 수 있어요 · 아래 서버 설정 확인"),
    ("10_320_cal.png", "top", "320px", "320px 확인",
     "좁은 폭에서도 여백·문구·시연 발행 유지 (콘솔 에러 0)"),
]

PAD = 26
GAP = 22
TOP = 112
COL_W = 760
MAX_H = 760
CAP_H = 96
COLS = 3

rows = [PANELS[i:i + COLS] for i in range(0, len(PANELS), COLS)]
heights = []
for r in rows:
    tallest = 0
    for fn, *_ in r:
        im = Image.open(SRC / fn)
        h = round(im.height * COL_W / im.width)
        tallest = max(tallest, min(h, MAX_H) if h < MAX_H else MAX_H)
    heights.append(tallest)

W = PAD + COLS * (COL_W + GAP)
H = TOP + sum(h + CAP_H for h in heights) + PAD
canvas = Image.new("RGB", (W, H), "#FBF4E6")
d = ImageDraw.Draw(canvas)
d.text((PAD, 26), "SNS부스트 v3.2.5 · 외부 검수 P0·P1·P2 마감 검수 (390×844 / 320 · Playwright)",
       font=font(35), fill="#1C1710")
d.text((PAD, 72), "v3.2.5 · snsboost-v3.2.5 · 빈 localStorage 새 컨텍스트 · 콘솔 에러 0건",
       font=font(21), fill="#867B68")

y = TOP
for ri, row in enumerate(rows):
    row_h = heights[ri]
    for ci, (fn, anchor, num, title, desc) in enumerate(row):
        img = Image.open(SRC / fn).convert("RGB")
        img = img.resize((COL_W, round(img.height * COL_W / img.width)), Image.LANCZOS)
        if img.height > row_h:
            cut = 0 if anchor == "top" else img.height - row_h
            img = img.crop((0, cut, COL_W, cut + row_h))
        x = PAD + ci * (COL_W + GAP)
        canvas.paste(img, (x, y))
        d.rectangle([x, y, x + COL_W - 1, y + img.height - 1], outline="#D8CBB0", width=2)
        cy = y + row_h + 14
        tw = d.textlength(num, font=font(19))
        d.rounded_rectangle([x, cy, x + tw + 24, cy + 32], radius=8, fill="#DE3550")
        d.text((x + 12, cy + 5), num, font=font(19), fill="#FFFFFF")
        d.text((x + tw + 36, cy + 3), title, font=font(23), fill="#1C1710")
        d.text((x, cy + 40), desc, font=font(18), fill="#6B5F4C")
    y += row_h + CAP_H

OUT.parent.mkdir(parents=True, exist_ok=True)
canvas.save(OUT, optimize=True)
print(OUT, canvas.size)
