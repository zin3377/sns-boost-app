#!/usr/bin/env python3
"""동영상 업로드가 실제로 카드 배경까지 이어지는지 확인 (시연 엔진)."""
import subprocess, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path("/workspace/work/snsboost-app")
PORT = 8795
srv = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT)], cwd=str(ROOT),
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1.2)
try:
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                           is_mobile=True, has_touch=True).new_page()
        errs = []
        pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
        pg.goto(f"http://127.0.0.1:{PORT}/index.html", wait_until="networkidle")
        pg.wait_for_timeout(800)
        if pg.locator('#obSkip').is_visible():
            pg.click('#obSkip'); pg.wait_for_timeout(300)
        pg.set_input_files('#mediaInput', '/workspace/_tmpmedia/testvid.mp4')
        pg.wait_for_timeout(2500)
        info = pg.evaluate("""() => ({
            note: (document.querySelector('#mediaNote')||{}).textContent,
            thumbs: document.querySelectorAll('#mediaRow .media-thumb').length,
            hasVideoTag: !!document.querySelector('#mediaRow video'),
            thumbImg: !!document.querySelector('#mediaRow .media-thumb img'),
            media: (window.S && S.media || []).map(m => ({t: m.type, poster: (m.poster||'').slice(0,20)}))
        })""")
        pg.fill('#memo', '동영상 테스트')
        pg.click('#makeBtn'); pg.wait_for_timeout(1500)
        res = pg.evaluate("""() => {
            const c = document.querySelector('#cardCanvas');
            return {url: location.hash, hasResult: !!(window.S && S.result),
                    cardLen: c ? (c.toDataURL ? c.toDataURL().length : -1) : -1};
        }""")
        pg.screenshot(path="/workspace/_ui_before/video_test.png")
        print({"info": info, "res": res, "errors": errs})
        b.close()
finally:
    srv.terminate()
