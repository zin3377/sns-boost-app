#!/usr/bin/env python3
"""v3.2.6 라이브 확인 — GitHub Pages가 실제로 v3.2.6을 내려주고, 메모·칩 페이드가 적용됐는지."""
import json, time
from pathlib import Path
from playwright.sync_api import sync_playwright

URL = "https://zin3377.github.io/sns-boost-app/"
OUT = Path("/workspace/_ui_verify/v326")

with sync_playwright() as p:
    b = p.chromium.launch()
    for w, h, mob, tag in [(390, 844, True, "live390"), (1280, 800, False, "live1280")]:
        ctx = b.new_context(viewport={"width": w, "height": h}, device_scale_factor=2,
                            is_mobile=mob, has_touch=mob, locale="ko-KR")
        pg = ctx.new_page()
        errs = []
        pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
        pg.on("pageerror", lambda e: errs.append("pageerror: " + str(e)))
        pg.goto(URL, wait_until="networkidle")
        time.sleep(2.5)
        pg.evaluate("document.querySelector('#obSkip') && document.querySelector('#obSkip').click()")
        time.sleep(2.4)
        d = pg.evaluate("""() => {
          const r = s => { const e = document.querySelector(s); if (!e) return null; const b = e.getBoundingClientRect();
            return {l: Math.round(b.left), t: Math.round(b.top), r: Math.round(b.right), b: Math.round(b.bottom)}; };
          const nav = r('#tabbar');
          const sec = [...document.querySelectorAll('#screen-make .sec')].find(e => e.textContent.includes('메모'));
          const sb = sec.getBoundingClientRect();
          const chip = document.querySelector('#industryChips');
          const cs = getComputedStyle(chip);
          return {title: document.title, brand: document.querySelector('.brand-name i').textContent,
                  nav, memoTitle: {t: Math.round(sb.top), b: Math.round(sb.bottom)},
                  gap: nav.t - Math.round(sb.bottom),
                  navHitsTitle: !(Math.round(sb.right) <= nav.l || Math.round(sb.left) >= nav.r || Math.round(sb.bottom) <= nav.t || Math.round(sb.top) >= nav.b),
                  chipFade: chip.classList.contains('fade-r'),
                  chipMask: (cs.maskImage || 'none').slice(0, 24),
                  chipOverflow: chip.scrollWidth - chip.clientWidth,
                  sw: (navigator.serviceWorker && navigator.serviceWorker.controller) ? true : false};
        }""")
        d["errors"] = errs
        print(tag, json.dumps(d, ensure_ascii=False))
        pg.screenshot(path=str(OUT / f"{tag}.png"))
        ctx.close()
    b.close()
