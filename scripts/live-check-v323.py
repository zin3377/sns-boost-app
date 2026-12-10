#!/usr/bin/env python3
"""배포된 GitHub Pages 라이브 점검 — 사진 편집기 + 핵심 키워드 (390x844)."""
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
        pg.click('#obSkip')
        pg.wait_for_timeout(400)

    out["sw"] = pg.evaluate("""async () => {
        try { const r = await fetch('sw.js'); const t = await r.text(); return (t.match(/VERSION = '([^']+)'/) || [])[1] || ''; }
        catch (e) { return 'ERR'; }
    }""")
    out["edit_btns"] = pg.evaluate("""() => {
        const i = document.querySelector('#mediaInput');
        i.focus();
        return {hasInput: !!i, hasEditor: !!document.querySelector('#editorModal'), hasKp: !!document.querySelector('#kpCard')};
    }""")

    # 사진 → 편집 → 적용
    pg.set_input_files("#mediaInput", "samples/latte.jpg")
    pg.wait_for_selector(".media-thumb img", timeout=8000)
    pg.wait_for_timeout(700)
    pg.locator(".media-thumb .edit").first.click()
    pg.wait_for_timeout(700)
    out["editor_open"] = pg.locator("#editorModal.on").count() == 1
    pg.click('#edPresets button[data-p="warm"]')
    pg.click('#edTabs button[data-ed="sticker"]')
    pg.wait_for_timeout(250)
    pg.locator(".ed-sticker").nth(4).click()
    pg.wait_for_timeout(300)
    pg.click("#edApply")
    pg.wait_for_timeout(1200)
    out["applied_badge"] = pg.locator(".media-thumb .edited").count()
    pg.screenshot(path="/workspace/_live_editor.png")

    # 핵심 키워드 → 5채널
    pg.evaluate("""() => {
        document.querySelector('#keyPhrases').value = '주차 2시간 무료, 예약은 프로필 링크';
        document.querySelector('#keyPhrases').dispatchEvent(new Event('input', {bubbles: true}));
    }""")
    pg.fill("#memo", "라이브 점검 · 딸기라떼 1+1 오후 5시까지")
    pg.click("#makeBtn")
    pg.wait_for_timeout(1800)
    ok = {}
    for plat in ["threads", "instagram", "place", "blog", "event"]:
        pg.click(f'#copyTabs button[data-plat="{plat}"]')
        pg.wait_for_timeout(300)
        t = pg.inner_text("#copyText").replace(" ", "")
        ok[plat] = ("주차2시간무료" in t) and ("예약은프로필링크" in t)
    out["phrases"] = ok
    out["phrases_all"] = all(ok.values())
    pg.screenshot(path="/workspace/_live_keyword.png")
    b.close()

out["console"] = [c for c in out["console"] if "favicon" not in c.lower()]
print(json.dumps(out, ensure_ascii=False, indent=2))
