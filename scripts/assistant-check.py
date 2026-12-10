#!/usr/bin/env python3
"""비서 화면: 대화가 길어져도 입력창이 하단 메뉴에 가리지 않는지 확인."""
import subprocess, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path("/workspace/work/snsboost-app"); OUT = Path("/workspace/_ui_verify"); PORT = 8805
srv = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT)], cwd=str(ROOT),
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1.2)
try:
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                           is_mobile=True, has_touch=True, locale="ko-KR").new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto(f"http://127.0.0.1:{PORT}/index.html", wait_until="networkidle"); pg.wait_for_timeout(900)
        if pg.locator('#obSkip').is_visible():
            pg.click('#obSkip'); pg.wait_for_timeout(300)
        pg.click('#tabbar button[data-go="assistant"]'); pg.wait_for_timeout(600)
        for q in ["오늘 딸기라떼 신메뉴 나왔어요", "주말 이벤트 안내 문구 써줘", "인스타용 짧은 버전으로"]:
            chip = pg.locator('#quickChips button').first
            if chip.count():
                chip.click()
            else:
                pg.fill('#chatInput', q); pg.click('#chatSend')
            pg.wait_for_timeout(1800)
        pg.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        pg.wait_for_timeout(600)
        res = pg.evaluate("""() => {
            const bar = document.querySelector('#tabbar').getBoundingClientRect();
            const comp = document.querySelector('.composer').getBoundingClientRect();
            return {composerBottom: Math.round(comp.bottom), barTop: Math.round(bar.top),
                    gap: Math.round(bar.top - comp.bottom),
                    overlap: comp.bottom > bar.top,
                    logH: Math.round(document.querySelector('#chatLog').getBoundingClientRect().height)};
        }""")
        pg.screenshot(path=str(OUT / "assistant_long.png"))
        print(res, errs)
        b.close()
finally:
    srv.terminate()
