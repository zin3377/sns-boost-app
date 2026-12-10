#!/usr/bin/env python3
"""SNS부스트 v3.2.3 · 원터치 사진 편집기 검수 (390x844, Playwright).

열기 → 회전/색감 → 스티커 추가 → 글씨 추가 → 드래그 → 적용 → 카드뉴스 반영까지
실제 화면에서 확인하고 컷 PNG + JSON 리포트를 남긴다.

사용: LD_LIBRARY_PATH=/workspace/.libs/root/usr/lib/x86_64-linux-gnu \
      python3 scripts/photo-editor-check.py [outdir]
"""
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/workspace/_photo_editor")
OUT.mkdir(parents=True, exist_ok=True)
PORT = 8799

from playwright.sync_api import sync_playwright

report = {"console_errors": [], "checks": {}, "shots": []}
srv = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT)], cwd=str(ROOT),
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1.2)


def shot(page, name, clip=None):
    p = OUT / f"{name}.png"
    page.screenshot(path=str(p), clip=clip)
    report["shots"].append(str(p))
    return p


def card_hash(page):
    return page.evaluate("""() => {
        const cv = document.querySelector('#cardCanvas');
        if (!cv) return '';
        try { return cv.toDataURL('image/jpeg', .5).slice(-4000); } catch (e) { return 'ERR'; }
    }""")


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

        # ---- 사진 올리기 (샘플 라떼)
        page.set_input_files("#mediaInput", str(ROOT / "samples" / "latte.jpg"))
        page.wait_for_selector(".media-thumb img", timeout=6000)
        page.wait_for_timeout(600)
        report["checks"]["thumb_count"] = page.locator(".media-thumb").count()
        report["checks"]["edit_btn_count"] = page.locator(".media-thumb .edit").count()
        page.locator(".media-thumb .edit").first.scroll_into_view_if_needed()
        page.wait_for_timeout(200)
        shot(page, "1_thumb_edit_btn")

        # ---- 편집기 열기
        page.locator(".media-thumb .edit").first.click()
        page.wait_for_timeout(500)
        report["checks"]["modal_open"] = page.locator("#editorModal.on").count() == 1
        report["checks"]["stage_size"] = page.evaluate("""() => {
            const s = document.querySelector('#edStage').getBoundingClientRect();
            return {w: Math.round(s.width), h: Math.round(s.height)};
        }""")
        report["checks"]["canvas_painted"] = page.evaluate("""() => {
            const cv = document.querySelector('#edCanvas');
            const c = cv.getContext('2d');
            const d = c.getImageData(0, 0, cv.width, cv.height).data;
            let n = 0;
            for (let i = 0; i < d.length; i += 4 * 97) if (d[i] + d[i+1] + d[i+2] > 40) n++;
            return n;
        }""")
        shot(page, "2_editor_open")

        # ---- 회전 · 색감 프리셋 · 밝기
        page.click("#edRotate")
        page.wait_for_timeout(300)
        report["checks"]["rot_after"] = page.evaluate("() => document.querySelector('#edCanvas').getAttribute('width')")
        page.click('#edPresets button[data-p="warm"]')
        page.wait_for_timeout(250)
        page.evaluate("""() => {
            const z = document.querySelector('#edZoom');
            z.value = '130'; z.dispatchEvent(new Event('input', {bubbles: true}));
            const b = document.querySelector('#edBright');
            b.value = '12'; b.dispatchEvent(new Event('input', {bubbles: true}));
        }""")
        page.wait_for_timeout(350)
        report["checks"]["zoom_val"] = page.inner_text("#edZoomVal")
        report["checks"]["bright_val"] = page.inner_text("#edBrightVal")
        shot(page, "3_rotate_preset")

        # ---- 스티커 2개
        page.click('#edTabs button[data-ed="sticker"]')
        page.wait_for_timeout(250)
        report["checks"]["sticker_count"] = page.locator(".ed-sticker").count()
        page.locator(".ed-sticker").nth(0).click()   # NEW
        page.wait_for_timeout(250)
        page.locator(".ed-sticker").nth(1).click()   # 1+1
        page.wait_for_timeout(350)
        report["checks"]["layers_after_sticker"] = page.evaluate("() => window.__edLayers ? window.__edLayers() : -1")
        shot(page, "4_stickers")

        # ---- 글쓰기
        page.click('#edTabs button[data-ed="text"]')
        page.wait_for_timeout(250)
        page.fill("#edText", "오늘만 1+1")
        page.click('#edBgs button[data-b="red"]')
        page.wait_for_timeout(150)
        page.click("#edTAdd")
        page.wait_for_timeout(350)
        report["checks"]["text_hint"] = page.inner_text("#edTextHint")
        shot(page, "5_text")

        # ---- 드래그로 글씨 옮기기 (캔버스 안쪽 좌표 계산)
        box = page.evaluate("""() => {
            const cv = document.querySelector('#edCanvas');
            const r = cv.getBoundingClientRect();
            return {x: r.left, y: r.top, w: r.width, h: r.height};
        }""")
        # 글씨는 y 0.64 지점 → 화면 좌표로 변환해 끌기
        sx = box["x"] + box["w"] * 0.5
        sy = box["y"] + box["h"] * 0.64
        page.mouse.move(sx, sy)
        page.mouse.down()
        page.mouse.move(sx, sy - box["h"] * 0.22, steps=8)
        page.mouse.up()
        page.wait_for_timeout(300)
        report["checks"]["drag_ok"] = page.evaluate("() => document.querySelector('#editorModal').classList.contains('on')")
        shot(page, "6_dragged")

        # ---- 카드뉴스 먼저 만들고 → 편집 적용 후 카드 변화 확인
        page.click("#edApply")
        page.wait_for_timeout(900)
        report["checks"]["modal_closed"] = page.locator("#editorModal.on").count() == 0
        report["checks"]["edited_badge"] = page.locator(".media-thumb .edited").count()
        page.wait_for_timeout(300)
        shot(page, "7_applied_thumb")

        page.fill("#memo", "오늘 딸기라떼 1+1 이벤트 오후 2시부터")
        page.click("#makeBtn")
        page.wait_for_timeout(1500)
        report["checks"]["result_visible"] = page.locator("#resultBody").is_visible()
        before = card_hash(page)
        shot(page, "8_card_edited_photo")

        # ---- 다시 열어 스티커를 더 얹고 적용 → 카드가 바뀌는지
        page.click('#tabbar button[data-go="make"]')
        page.wait_for_timeout(500)
        page.locator(".media-thumb .edit").first.click()
        page.wait_for_timeout(600)
        report["checks"]["reopen_keeps_state"] = page.evaluate("""() => {
            const z = document.querySelector('#edZoom').value;
            const b = document.querySelector('#edBright').value;
            const p = document.querySelector('#edPresets button.on').getAttribute('data-p');
            return {zoom: z, bright: b, preset: p};
        }""")
        page.click('#edTabs button[data-ed="sticker"]')
        page.wait_for_timeout(200)
        page.locator(".ed-sticker").nth(6).click()   # 🔥
        page.wait_for_timeout(300)
        shot(page, "9_reopen_sticker")
        page.click("#edApply")
        page.wait_for_timeout(1000)
        page.click('#tabbar button[data-go="result"]')
        page.wait_for_timeout(800)
        after = card_hash(page)
        report["checks"]["card_changed_after_apply"] = bool(before) and bool(after) and before != after
        shot(page, "10_card_after_second_edit")

        # ---- 원본 복원
        page.click('#tabbar button[data-go="make"]')
        page.wait_for_timeout(500)
        page.locator(".media-thumb .edit").first.click()
        page.wait_for_timeout(500)
        page.click("#edRestore")
        page.wait_for_timeout(300)
        report["checks"]["reset_zoom"] = page.evaluate("() => document.querySelector('#edZoom').value")
        page.click("#edApply")
        page.wait_for_timeout(900)
        report["checks"]["edited_badge_after_restore"] = page.locator(".media-thumb .edited").count()
        page.click('#tabbar button[data-go="result"]')
        page.wait_for_timeout(700)
        restored = card_hash(page)
        report["checks"]["card_back_to_original"] = bool(restored) and restored != after
        shot(page, "11_restored")

        # ---- 1:1 비율 확인
        page.click('#tabbar button[data-go="make"]')
        page.wait_for_timeout(400)
        page.locator(".media-thumb .edit").first.click()
        page.wait_for_timeout(450)
        page.click('#edRatio button[data-r="1:1"]')
        page.wait_for_timeout(350)
        report["checks"]["ratio_stage"] = page.evaluate("""() => {
            const s = document.querySelector('#edStage').getBoundingClientRect();
            return {w: Math.round(s.width), h: Math.round(s.height)};
        }""")
        shot(page, "12_ratio_1_1")
        page.click("#edCancel")
        page.wait_for_timeout(300)
        report["checks"]["cancel_closed"] = page.locator("#editorModal.on").count() == 0

        # ---- 320px 좁은 화면 확인
        page.set_viewport_size({"width": 320, "height": 640})
        page.wait_for_timeout(500)
        page.locator(".media-thumb .edit").first.click()
        page.wait_for_timeout(550)
        report["checks"]["narrow_overflow"] = page.evaluate(
            "() => document.documentElement.scrollWidth - window.innerWidth")
        report["checks"]["narrow_foot_visible"] = page.evaluate("""() => {
            const f = document.querySelector('.ed-foot').getBoundingClientRect();
            const s = document.querySelector('#edStage').getBoundingClientRect();
            return {footBottom: Math.round(f.bottom), vh: window.innerHeight, stageW: Math.round(s.width)};
        }""")
        shot(page, "13_320px")
        page.click("#edCancel")

        # ---- 테마(다크) 확인
        page.set_viewport_size({"width": 390, "height": 844})
        page.wait_for_timeout(300)
        page.click('#themeBar button[data-theme="dark"]')
        page.wait_for_timeout(350)
        page.locator(".media-thumb .edit").first.click()
        page.wait_for_timeout(600)
        shot(page, "14_dark")
        page.click("#edCancel")
        page.click('#themeBar button[data-theme="cream"]')

        browser.close()
finally:
    srv.terminate()

report["console_errors"] = [e for e in report["console_errors"] if "favicon" not in e.lower()]
print(json.dumps(report, ensure_ascii=False, indent=2))
(OUT / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
