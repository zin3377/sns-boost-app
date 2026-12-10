#!/usr/bin/env python3
"""다크/화이트 테마에서 발행 안내·칩 페이드 확인."""
import subprocess, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path("/workspace/work/snsboost-app"); OUT = Path("/workspace/_ui_verify"); PORT = 8804
srv = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT)], cwd=str(ROOT),
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1.2)
try:
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                           is_mobile=True, has_touch=True, locale="ko-KR").new_page()
        pg.goto(f"http://127.0.0.1:{PORT}/index.html", wait_until="networkidle"); pg.wait_for_timeout(900)
        if pg.locator('#obSkip').is_visible():
            pg.click('#obSkip'); pg.wait_for_timeout(300)
        pg.fill('#memo', '테마 점검 딸기라떼')
        pg.click('#makeBtn'); pg.wait_for_timeout(3200)
        for theme in ["dark", "white"]:
            pg.click(f'#themeBar button[data-theme="{theme}"]'); pg.wait_for_timeout(500)
            pg.evaluate("() => document.querySelector('.publish').scrollIntoView({block:'center'})")
            pg.wait_for_timeout(500)
            pg.screenshot(path=str(OUT / f"theme_{theme}_publish.png"))
        b.close()
finally:
    srv.terminate()
print("ok")
