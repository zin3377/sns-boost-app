#!/usr/bin/env python3
"""SNS부스트 v3.2.3 검수 컷 — 사진 편집기 + 핵심 키워드 (390x844, Playwright).

결과: /workspace/_photo_editor_final/*.png (검수 이미지 합성용 6컷)
사용: LD_LIBRARY_PATH=/workspace/.libs/root/usr/lib/x86_64-linux-gnu python3 scripts/photo-editor-shots.py
"""
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = Path("/workspace/_photo_editor_final")
OUT.mkdir(parents=True, exist_ok=True)
PORT = 8803

from playwright.sync_api import sync_playwright

report = {"console_errors": [], "checks": {}}
srv = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT)], cwd=str(ROOT),
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1.2)

PHRASES = "주차 2시간 무료, 예약은 프로필 링크"
want = [p.strip() for p in PHRASES.split(",")]

try:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                  is_mobile=True, has_touch=True, locale="ko-KR")
        page = ctx.new_page()
        page.on("console", lambda m: report["console_errors"].append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: report["console_errors"].append("pageerror: " + str(e)))
        page.goto(f"http://127.0.0.1:{PORT}/index.html", wait_until="networkidle")
        page.wait_for_timeout(800)
        for sel in ("#obSkip", "#obSkipX"):
            try:
                if page.locator(sel).is_visible():
                    page.click(sel)
                    page.wait_for_timeout(350)
            except Exception:
                pass

        # 1 · 사진 올린 자리 (연필 버튼)
        page.fill("#shopDesc", "딸기라떼가 시그니처인 동네 카페예요")
        page.set_input_files("#mediaInput", str(ROOT / "samples" / "latte.jpg"))
        page.wait_for_selector(".media-thumb img")
        page.wait_for_timeout(700)
        page.locator(".media-box").scroll_into_view_if_needed()
        page.wait_for_timeout(600)
        page.evaluate("() => window.scrollBy(0, -120)")
        page.wait_for_timeout(2600)
        page.screenshot(path=str(OUT / "1_entry.png"))

        # 2 · 편집기 보정 (회전 + 화사하게 + 확대)
        page.locator(".media-thumb .edit").first.click()
        page.wait_for_timeout(600)
        page.click('#edPresets button[data-p="bright"]')
        page.evaluate("""() => {
            const z = document.querySelector('#edZoom');
            z.value = '125'; z.dispatchEvent(new Event('input', {bubbles: true}));
            const b = document.querySelector('#edBright');
            b.value = '10'; b.dispatchEvent(new Event('input', {bubbles: true}));
        }""")
        page.wait_for_timeout(450)
        page.screenshot(path=str(OUT / "2_adjust.png"))

        # 3 · 스티커 + 글씨
        page.click('#edTabs button[data-ed="sticker"]')
        page.wait_for_timeout(250)
        page.locator(".ed-sticker").nth(0).click()   # NEW
        page.wait_for_timeout(250)
        page.click('#edTabs button[data-ed="text"]')
        page.wait_for_timeout(250)
        page.fill("#edText", "오늘만 1+1")
        page.evaluate("""() => {
            const t = document.querySelector('#edTSize');
            t.value = '8'; t.dispatchEvent(new Event('input', {bubbles: true}));
        }""")
        page.click('#edBgs button[data-b="red"]')
        page.wait_for_timeout(150)
        page.click("#edTAdd")
        page.wait_for_timeout(350)
        # 글씨를 위로 조금 올려 사진 가운데에
        pb = page.evaluate("""() => {
            const cv = document.querySelector('#edCanvas');
            const r = cv.getBoundingClientRect();
            return {x: r.left, y: r.top, w: r.width, h: r.height};
        }""")
        sx = pb["x"] + pb["w"] * 0.5
        sy = pb["y"] + pb["h"] * 0.64
        page.mouse.move(sx, sy)
        page.mouse.down()
        page.mouse.move(sx, sy - pb["h"] * 0.10, steps=6)
        page.mouse.up()
        page.wait_for_timeout(2600)
        page.screenshot(path=str(OUT / "3_sticker_text.png"))

        # 적용
        page.click("#edApply")
        page.wait_for_timeout(1100)
        report["checks"]["applied"] = page.locator(".media-thumb .edited").count() == 1

        # 4 · 카드뉴스에 반영
        page.fill("#memo", "오늘 딸기라떼 1+1 이벤트 오후 2시부터 5시까지")
        page.evaluate("""() => {
            const c = document.querySelector('#kpCard');
            if (document.querySelector('#kpBody').hidden) document.querySelector('#kpToggle').click();
            document.querySelector('#keyPhrases').value = '주차 2시간 무료, 예약은 프로필 링크';
            document.querySelector('#keyPhrases').dispatchEvent(new Event('input', {bubbles: true}));
        }""")
        page.wait_for_timeout(300)
        page.click("#makeBtn")
        page.wait_for_timeout(1700)
        page.evaluate("() => window.scrollTo(0, 0)")
        page.wait_for_timeout(2400)
        page.screenshot(path=str(OUT / "4_card.png"))

        # 5 · 핵심 키워드 카드 (스튜디오 · 메모 바로 아래)
        page.click('#tabbar button[data-go="make"]')
        page.wait_for_timeout(500)
        page.evaluate("""() => {
            const el = document.querySelector('#kpCard');
            el.scrollIntoView({block: 'center'});
        }""")
        page.wait_for_timeout(400)
        page.screenshot(path=str(OUT / "5_keyword.png"))

        # 6 · 5채널 본문 반영 (스레드/블로그)
        page.click('#tabbar button[data-go="result"]')
        page.wait_for_timeout(600)
        page.click('#copyTabs button[data-plat="threads"]')
        page.wait_for_timeout(400)
        page.locator("#copyText").scroll_into_view_if_needed()
        page.wait_for_timeout(300)
        page.screenshot(path=str(OUT / "6_channels.png"))

        # 검증 요약 (5채널 전부)
        ok = {}
        for plat, label in [("threads", "스레드"), ("instagram", "인스타"), ("place", "플레이스"), ("blog", "블로그"), ("event", "이벤트")]:
            page.click(f'#copyTabs button[data-plat="{plat}"]')
            page.wait_for_timeout(300)
            txt = page.inner_text("#copyText").replace(" ", "")
            ok[label] = all(w.replace(" ", "") in txt for w in want)
        report["checks"]["phrases_all_channels"] = ok
        report["checks"]["console_clean"] = len(report["console_errors"]) == 0
        browser.close()
finally:
    srv.terminate()

print(json.dumps(report, ensure_ascii=False, indent=2))
