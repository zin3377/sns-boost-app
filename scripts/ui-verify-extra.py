#!/usr/bin/env python3
"""추가 검수: 작은 화면(320x568)·가로 화면(900+ 넓은 창)·다크 테마 + 칩 확대 컷."""
import json
import subprocess
import sys
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path("/workspace/work/snsboost-app")
OUT = Path("/workspace/_ui_verify")
PORT = 8797
srv = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT)], cwd=str(ROOT),
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1.2)

OVERLAP = """() => {
  const bar = document.querySelector('#tabbar').getBoundingClientRect();
  const cy = window.innerHeight;
  let worst = null;
  document.querySelectorAll('main button, main .panel, main p, main .cta, main .note, main .cal-day').forEach(el => {
    const r = el.getBoundingClientRect();
    if (r.width < 4 || r.height < 2 || r.bottom > cy + 2) return;
    const cov = Math.min(r.bottom, cy) - Math.max(r.top, bar.top);
    if (cov > 1 && (!worst || cov > worst.cov)) worst = {cov: Math.round(cov), t: (el.textContent||'').replace(/\\s+/g,' ').trim().slice(0,40)};
  });
  return {worst, hOverflow: document.documentElement.scrollWidth - window.innerWidth};
}"""

out = {}
try:
    with sync_playwright() as p:
        b = p.chromium.launch()
        # A) 작은 화면 + 다크 테마 + 칩 확대
        ctx = b.new_context(viewport={"width": 320, "height": 568}, device_scale_factor=3,
                            is_mobile=True, has_touch=True)
        pg = ctx.new_page()
        errs = []
        pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto(f"http://127.0.0.1:{PORT}/index.html", wait_until="networkidle")
        pg.wait_for_timeout(800)
        if pg.locator('#obSkip').is_visible():
            pg.click('#obSkip'); pg.wait_for_timeout(300)
        pg.screenshot(path=str(OUT / "s320_make_top.png"))
        small = {}
        for tab in ["make", "setup", "calendar"]:
            pg.click(f'#tabbar button[data-go="{tab}"]'); pg.wait_for_timeout(500)
            pg.evaluate("window.scrollTo(0, document.body.scrollHeight)"); pg.wait_for_timeout(500)
            small[tab] = pg.evaluate(OVERLAP)
        out["small320"] = small
        out["small320_errors"] = errs

        # 다크 테마
        pg.evaluate("window.scrollTo(0,0)")
        pg.click('#tabbar button[data-go="make"]'); pg.wait_for_timeout(400)
        pg.click('#themeBar button[data-theme="dark"]'); pg.wait_for_timeout(500)
        pg.screenshot(path=str(OUT / "dark_make.png"))
        pg.locator('#industryChips').screenshot(path=str(OUT / "chips_dark.png"))
        pg.click('#themeBar button[data-theme="cream"]'); pg.wait_for_timeout(300)
        pg.locator('#industryChips').screenshot(path=str(OUT / "chips_cream.png"))

        # B) 넓은 창(데스크톱) 레이아웃
        ctx2 = b.new_context(viewport={"width": 1280, "height": 900})
        pg2 = ctx2.new_page()
        pg2.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
        pg2.goto(f"http://127.0.0.1:{PORT}/index.html", wait_until="networkidle")
        pg2.wait_for_timeout(800)
        if pg2.locator('#obSkip').is_visible():
            pg2.click('#obSkip'); pg2.wait_for_timeout(300)
        pg2.evaluate("window.scrollTo(0, document.body.scrollHeight)"); pg2.wait_for_timeout(400)
        out["wide"] = pg2.evaluate("""() => {
            const bar = document.querySelector('#tabbar').getBoundingClientRect();
            const main = document.querySelector('main');
            let last = null;
            const els = [...document.querySelectorAll('main *')].filter(e => e.getBoundingClientRect().height > 2);
            els.forEach(e => { const r = e.getBoundingClientRect();
                if (!last || r.bottom > last.b) last = {b: Math.round(r.bottom), t: (e.textContent||'').replace(/\\s+/g,' ').trim().slice(0,30)}; });
            return {barTop: Math.round(bar.top), mainPad: getComputedStyle(main).paddingBottom, lastEl: last,
                    gap: last ? Math.round(bar.top - last.b) : null};
        }""")
        pg2.screenshot(path=str(OUT / "wide_make.png"))
        b.close()
finally:
    srv.terminate()
print(json.dumps(out, ensure_ascii=False, indent=1))
