#!/usr/bin/env python3
"""SNS부스트 v3.2.3 · 핵심 키워드(꼭 넣을 문장) 검수 (390x844, Playwright).

입력 → 저장/동기화 → 카드뉴스 생성 → 5채널 본문 포함 여부를 실제 화면에서 확인.

사용: LD_LIBRARY_PATH=/workspace/.libs/root/usr/lib/x86_64-linux-gnu \
      python3 scripts/keyphrase-check.py [outdir]
"""
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/workspace/_keyphrase")
OUT.mkdir(parents=True, exist_ok=True)
PORT = 8801

from playwright.sync_api import sync_playwright

PHRASES = ["주차 2시간 무료", "예약은 프로필 링크"]
PLATS = [("threads", "스레드"), ("instagram", "인스타"), ("place", "플레이스"), ("blog", "블로그"), ("event", "이벤트")]

report = {"console_errors": [], "checks": {}, "shots": []}
srv = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT)], cwd=str(ROOT),
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1.2)


def shot(page, name):
    p = OUT / f"{name}.png"
    page.screenshot(path=str(p), full_page=False)
    report["shots"].append(str(p))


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

        # 스튜디오 · 메모 바로 아래 접이식 카드
        page.fill("#memo", "오늘 딸기라떼 1+1 이벤트 오후 2시부터 5시까지")
        card = page.locator("#kpCard")
        card.scroll_into_view_if_needed()
        page.wait_for_timeout(300)
        report["checks"]["card_collapsed_initially"] = page.locator("#kpBody").is_hidden()
        report["checks"]["card_row_text"] = page.inner_text("#kpTxt")
        report["checks"]["card_height_px"] = page.evaluate(
            "() => Math.round(document.querySelector('#kpCard').getBoundingClientRect().height)")
        shot(page, "1_studio_kp_collapsed")

        page.click("#kpToggle")
        page.wait_for_timeout(350)
        report["checks"]["expanded"] = page.locator("#kpBody").is_visible()
        page.fill("#keyPhrases", ", ".join(PHRASES))
        page.wait_for_timeout(250)
        shot(page, "2_studio_kp_typed")
        report["checks"]["row_after_typing"] = page.inner_text("#kpTxt")

        # 설정 A 동기화
        page.click('#tabbar button[data-go="setup"]')
        page.wait_for_timeout(500)
        report["checks"]["settings_value"] = page.input_value("#keyPhrasesS")
        page.locator("#kpCardS").scroll_into_view_if_needed()
        page.wait_for_timeout(250)
        shot(page, "3_settings_synced")

        # 설정에서 고치면 스튜디오도 바뀌는지
        page.click("#kpToggleS")
        page.wait_for_timeout(250)
        page.fill("#keyPhrasesS", ", ".join(PHRASES + ["단체 예약 가능"]))
        page.wait_for_timeout(250)
        page.click('#tabbar button[data-go="make"]')
        page.wait_for_timeout(400)
        report["checks"]["studio_value_after_settings_edit"] = page.input_value("#keyPhrases")
        page.fill("#keyPhrases", ", ".join(PHRASES))
        page.wait_for_timeout(200)

        # 생성
        page.click("#makeBtn")
        page.wait_for_timeout(1600)
        report["checks"]["result_visible"] = page.locator("#resultBody").is_visible()

        found = {}
        for plat, label in PLATS:
            page.click(f'#copyTabs button[data-plat="{plat}"]')
            page.wait_for_timeout(350)
            txt = page.inner_text("#copyText")
            found[plat] = {ph: (ph.replace(" ", "") in txt.replace(" ", "")) for ph in PHRASES}
            found[plat]["chars"] = len(txt)
            if plat == "threads":
                page.locator("#copyText").scroll_into_view_if_needed()
                page.wait_for_timeout(200)
                shot(page, "4_copy_threads")
        report["checks"]["phrase_in_channels"] = found
        report["checks"]["all_channels_ok"] = all(all(v[k] for k in PHRASES) for v in found.values())

        page.click('#copyTabs button[data-plat="blog"]')
        page.wait_for_timeout(400)
        page.locator("#copyText").scroll_into_view_if_needed()
        shot(page, "5_copy_blog")

        # 저장 유지 (새로 열어도 남아 있는지)
        page.reload(wait_until="networkidle")
        page.wait_for_timeout(900)
        for sel in ("#obSkip", "#obSkipX"):
            try:
                if page.locator(sel).is_visible():
                    page.click(sel)
                    page.wait_for_timeout(300)
            except Exception:
                pass
        report["checks"]["persisted_after_reload"] = page.input_value("#keyPhrases")
        page.locator("#kpCard").scroll_into_view_if_needed()
        page.wait_for_timeout(250)
        shot(page, "6_after_reload")

        # 320px
        page.set_viewport_size({"width": 320, "height": 640})
        page.wait_for_timeout(450)
        report["checks"]["narrow_overflow"] = page.evaluate(
            "() => document.documentElement.scrollWidth - window.innerWidth")
        page.click("#kpToggle")
        page.wait_for_timeout(300)
        page.locator("#kpCard").scroll_into_view_if_needed()
        shot(page, "7_320px")

        browser.close()
finally:
    srv.terminate()

report["console_errors"] = [e for e in report["console_errors"] if "favicon" not in e.lower()]
print(json.dumps(report, ensure_ascii=False, indent=2))
(OUT / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
