#!/usr/bin/env python3
"""320 폭 전체 화면 훑기 (keep-all 줄바꿈 부작용 점검)."""
import subprocess, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path("/workspace/work/snsboost-app")
OUT = Path("/workspace/_ui_verify")
PORT = 8798
srv = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT)], cwd=str(ROOT),
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1.2)
try:
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 320, "height": 568}, device_scale_factor=3,
                            is_mobile=True, has_touch=True)
        pg = ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto(f"http://127.0.0.1:{PORT}/index.html", wait_until="networkidle")
        pg.wait_for_timeout(800)
        if pg.locator('#obSkip').is_visible():
            pg.click('#obSkip'); pg.wait_for_timeout(300)
        pg.fill('#memo', '오늘 딸기라떼 신메뉴 나왔어요')
        pg.click('#makeBtn'); pg.wait_for_timeout(1300)
        for tab in ["make", "result", "assistant", "calendar", "setup"]:
            pg.click(f'#tabbar button[data-go="{tab}"]'); pg.wait_for_timeout(600)
            pg.evaluate("window.scrollTo(0,0)"); pg.wait_for_timeout(200)
            pg.screenshot(path=str(OUT / f"s320_{tab}_a.png"))
            pg.evaluate("window.scrollTo(0, document.body.scrollHeight/2)"); pg.wait_for_timeout(400)
            pg.screenshot(path=str(OUT / f"s320_{tab}_b.png"))
            pg.evaluate("window.scrollTo(0, document.body.scrollHeight)"); pg.wait_for_timeout(400)
            pg.screenshot(path=str(OUT / f"s320_{tab}_c.png"))
        print({"errors": errs})
        b.close()
finally:
    srv.terminate()
