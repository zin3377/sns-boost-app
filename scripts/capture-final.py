#!/usr/bin/env python3
"""검수용 컷 6장을 정확한 위치에서 다시 찍는다 (390x844 · DPR2)."""
import subprocess, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path("/workspace/work/snsboost-app")
OUT = Path("/workspace/_ui_verify/final")
OUT.mkdir(parents=True, exist_ok=True)
PORT = 8799
srv = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT)], cwd=str(ROOT),
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1.2)


def clip_shot(pg, name, selector, offset=0, height=430, block="start"):
    pg.evaluate("""([sel, off, block]) => {
        const el = document.querySelector(sel);
        el.scrollIntoView({block: block});
        window.scrollBy(0, off);
    }""", [selector, offset, block])
    pg.wait_for_timeout(500)
    top = pg.evaluate("""(sel) => Math.round(document.querySelector(sel).getBoundingClientRect().top)""", selector)
    y = max(0, min(844 - height, top))
    pg.screenshot(path=str(OUT / f"{name}.png"), clip={"x": 0, "y": y, "width": 390, "height": height})


try:
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                            is_mobile=True, has_touch=True, locale="ko-KR")
        pg = ctx.new_page()
        pg.goto(f"http://127.0.0.1:{PORT}/index.html", wait_until="networkidle")
        pg.wait_for_timeout(900)
        if pg.locator('#obSkip').is_visible():
            pg.click('#obSkip'); pg.wait_for_timeout(400)

        # 4) 업종 칩 (스튜디오 상단)
        pg.evaluate("window.scrollTo(0,0)")
        pg.wait_for_timeout(400)
        pg.screenshot(path=str(OUT / "4_chips.png"), clip={"x": 0, "y": 400, "width": 390, "height": 300})

        # 6) 2단계 사진
        pg.evaluate("document.querySelectorAll('#view-studio .sec')[1].scrollIntoView({block:'start'})")
        pg.wait_for_timeout(500)
        top = pg.evaluate("() => Math.round(document.querySelectorAll('#view-studio .sec')[1].getBoundingClientRect().top)")
        pg.screenshot(path=str(OUT / "6_photo.png"), clip={"x": 0, "y": max(0, top - 10), "width": 390, "height": 420})

        # 카드 만들기 -> 결과 화면
        pg.fill('#memo', '오늘 딸기라떼 신메뉴 나왔어요')
        pg.click('#makeBtn')
        pg.wait_for_timeout(1500)

        # 2) 발행 블록
        clip_shot(pg, "2_publish", ".publish", offset=-40, height=450, block="center")

        # 5) 캘린더
        pg.click('#tabbar button[data-go="calendar"]')
        pg.wait_for_timeout(700)
        pg.evaluate("window.scrollTo(0,0)"); pg.wait_for_timeout(400)
        pg.screenshot(path=str(OUT / "5_calendar.png"), clip={"x": 0, "y": 60, "width": 390, "height": 470})

        # 3) 이 앱에 대해
        pg.click('#tabbar button[data-go="setup"]')
        pg.wait_for_timeout(700)
        clip_shot(pg, "3_about", "#view-setup .sec:nth-of-type(1)", offset=0, height=420, block="center")
        # sec 선택이 애매할 수 있어 텍스트 기준으로 다시
        pg.evaluate("""() => {
            const h = [...document.querySelectorAll('#view-setup .note')].find(n => n.textContent.includes('v3.2에서'));
            h.scrollIntoView({block:'center'});
        }""")
        pg.wait_for_timeout(500)
        pg.screenshot(path=str(OUT / "3_about.png"), clip={"x": 0, "y": 150, "width": 390, "height": 430})

        # 1) 설정 하단 (마지막 카드 + 탭바)
        pg.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        pg.wait_for_timeout(700)
        pg.screenshot(path=str(OUT / "1_bottom.png"), clip={"x": 0, "y": 330, "width": 390, "height": 514})
        print("done")
        b.close()
finally:
    srv.terminate()
