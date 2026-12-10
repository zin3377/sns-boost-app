#!/usr/bin/env python3
"""SNS부스트 v3.2 · 390x844 모바일 UI 점검 스크립트.

- 온보딩을 닫고 메모로 카드를 만든 뒤 5개 탭(스튜디오·카드문구·비서·캘린더·설정)을
  열어 스크롤 끝까지 내리고, 하단 고정 메뉴(tabbar)가 본문 마지막 요소를 가리는지 측정한다.
- 각 화면 스크린샷 + 콘솔 에러 수집.

사용:  LD_LIBRARY_PATH=/workspace/.libs/root/usr/lib/x86_64-linux-gnu python3 scripts/ui-audit.py [outdir]
"""
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "_ui_audit"
OUT.mkdir(parents=True, exist_ok=True)
PORT = 8791

from playwright.sync_api import sync_playwright

OVERLAP_JS = """() => {
    const bar = document.querySelector('#tabbar');
    const barTop = bar.getBoundingClientRect().top;
    const cy = window.innerHeight;
    let worst = null;
    const sel = 'main button, main .panel, main .note, main p, main a, main .preset, main .lib-item, main .cal-day, main .hist-item, main .mini-cta, main .cc-card, main h2, main h3, main img, main .msg, main .cta, main .posted';
    document.querySelectorAll(sel).forEach(el => {
        const r = el.getBoundingClientRect();
        if (r.width < 4 || r.height < 2) return;
        if (r.bottom > cy + 2) return;   // 화면 밖(아래)은 제외
        const covered = Math.min(r.bottom, cy) - Math.max(r.top, barTop);
        if (covered > 1 && (!worst || covered > worst.covered)) {
            worst = {
                covered: Math.round(covered),
                tag: el.tagName.toLowerCase(),
                cls: (el.className || '').toString().slice(0, 40),
                text: (el.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 60),
                top: Math.round(r.top), bottom: Math.round(r.bottom)
            };
        }
    });
    const bodyPad = getComputedStyle(document.body).paddingBottom;
    const mainPad = getComputedStyle(document.querySelector('main')).paddingBottom;
    const docH = document.documentElement.scrollHeight;
    return {barTop: Math.round(barTop), barH: Math.round(bar.getBoundingClientRect().height),
            bodyPadBottom: bodyPad, mainPadBottom: mainPad,
            scrollY: Math.round(window.scrollY),
            maxScroll: Math.round(Math.max(0, docH - window.innerHeight)),
            docH: Math.round(docH), worst: worst};
}"""

srv = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT)], cwd=str(ROOT),
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1.2)

report = {"console_errors": [], "tabs": {}}
try:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                  is_mobile=True, has_touch=True, locale="ko-KR")
        page = ctx.new_page()
        page.on("console", lambda m: report["console_errors"].append(m.text)
                if m.type == "error" else None)
        page.on("pageerror", lambda e: report["console_errors"].append("pageerror: " + str(e)))
        page.goto(f"http://127.0.0.1:{PORT}/index.html", wait_until="networkidle")
        page.wait_for_timeout(900)
        if page.locator('#obSkip').is_visible():
            page.click('#obSkip')
            page.wait_for_timeout(400)

        # 카드 한 번 만들기 (시연 엔진)
        page.fill('#memo', '오늘 딸기라떼 신메뉴 나왔어요')
        page.click('#makeBtn')
        page.wait_for_timeout(1200)

        for tab in ["make", "result", "assistant", "calendar", "setup"]:
            page.click(f'#tabbar button[data-go="{tab}"]')
            page.wait_for_timeout(600)
            page.screenshot(path=str(OUT / f"01_{tab}_top.png"))
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(600)
            report["tabs"][tab] = page.evaluate(OVERLAP_JS)
            page.screenshot(path=str(OUT / f"02_{tab}_bottom.png"))

        # 발행 블록 위치로 이동 (2번 항목 검수)
        page.click('#tabbar button[data-go="result"]')
        page.wait_for_timeout(500)
        page.evaluate("document.querySelector('.publish').scrollIntoView({block:'center'})")
        page.wait_for_timeout(400)
        page.screenshot(path=str(OUT / "03_publish_block.png"))
        report["publish"] = page.evaluate("""() => {
            const b = document.querySelector('#publishBtn'), n = document.querySelector('#pubNote');
            return {btn: b && b.textContent.trim(), note: n && n.textContent.trim(),
                    noteColor: n && getComputedStyle(n).color,
                    btnW: b && Math.round(b.getBoundingClientRect().width)};
        }""")
        browser.close()
finally:
    srv.terminate()

print(json.dumps(report, ensure_ascii=False, indent=1))
