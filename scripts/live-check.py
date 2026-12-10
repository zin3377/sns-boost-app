#!/usr/bin/env python3
"""배포된 GitHub Pages 라이브 화면 점검 (390x844)."""
import json
from playwright.sync_api import sync_playwright

URL = "https://zin3377.github.io/sns-boost-app/"
out = {"console": [], "failed": []}
with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                        is_mobile=True, has_touch=True, locale="ko-KR")
    pg = ctx.new_page()
    pg.on("console", lambda m: out["console"].append(m.text) if m.type == "error" else None)
    pg.on("pageerror", lambda e: out["console"].append("pageerror: " + str(e)))
    pg.on("response", lambda r: out["failed"].append(f"{r.status} {r.url}") if r.status >= 400 else None)
    pg.goto(URL, wait_until="networkidle")
    pg.wait_for_timeout(1500)
    if pg.locator('#obSkip').is_visible():
        pg.click('#obSkip'); pg.wait_for_timeout(400)
    pg.fill('#memo', '라이브 점검 딸기라떼')
    pg.click('#makeBtn'); pg.wait_for_timeout(1500)
    out["publish"] = pg.evaluate("""() => {
        const b = document.querySelector('#publishBtn'), n = document.querySelector('#pubNote');
        b.scrollIntoView({block:'center'});
        return {btn: b.textContent.trim(), note: n.textContent.trim(), demo: n.classList.contains('demo')};
    }""")
    pg.screenshot(path="/workspace/_ui_verify/live_publish.png")
    pg.click('#tabbar button[data-go="calendar"]'); pg.wait_for_timeout(700)
    out["calendar"] = pg.evaluate("() => document.querySelector('#calTitle').textContent.trim()")
    pg.screenshot(path="/workspace/_ui_verify/live_calendar.png")
    pg.click('#tabbar button[data-go="make"]'); pg.wait_for_timeout(500)
    pg.evaluate("window.scrollTo(0, document.body.scrollHeight)"); pg.wait_for_timeout(600)
    out["bottom_clear"] = pg.evaluate("""() => {
        const bar = document.querySelector('#tabbar').getBoundingClientRect();
        const cy = innerHeight; let worst = null;
        document.querySelectorAll('main button, main .panel, main p').forEach(el => {
            const r = el.getBoundingClientRect();
            if (r.height < 2 || r.bottom > cy + 2) return;
            const cov = Math.min(r.bottom, cy) - Math.max(r.top, bar.top);
            if (cov > 1 && (!worst || cov > worst)) worst = Math.round(cov);
        });
        return {worst, sw: (navigator.serviceWorker && navigator.serviceWorker.controller) ? 'controlled' : 'none'};
    }""")
    pg.screenshot(path="/workspace/_ui_verify/live_bottom.png")
    b.close()
print(json.dumps(out, ensure_ascii=False, indent=1))
