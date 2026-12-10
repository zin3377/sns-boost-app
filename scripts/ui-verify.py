#!/usr/bin/env python3
"""SNS부스트 v3.2 · 6가지 수정 검수 (390x844, Playwright).

각 항목을 실제 화면에서 확인하고 JSON 리포트 + 검수용 스크린샷을 남긴다.
사용: LD_LIBRARY_PATH=/workspace/.libs/root/usr/lib/x86_64-linux-gnu python3 scripts/ui-verify.py [outdir]
"""
import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/workspace/_ui_verify")
OUT.mkdir(parents=True, exist_ok=True)
PORT = 8796

from playwright.sync_api import sync_playwright

TABS = ["make", "result", "assistant", "calendar", "setup"]

OVERLAP_JS = """() => {
    const bar = document.querySelector('#tabbar');
    const barTop = bar.getBoundingClientRect().top;
    const cy = window.innerHeight;
    let worst = null;
    document.querySelectorAll('main button, main .panel, main .note, main p, main a, main .preset, main .lib-item, main .cal-day, main .hist-item, main .mini-cta, main .cc-card, main h2, main h3, main img, main .msg, main .cta, main .posted').forEach(el => {
        const r = el.getBoundingClientRect();
        if (r.width < 4 || r.height < 2) return;
        if (r.bottom > cy + 2) return;
        const covered = Math.min(r.bottom, cy) - Math.max(r.top, barTop);
        if (covered > 1 && (!worst || covered > worst.covered)) {
            worst = {covered: Math.round(covered), tag: el.tagName.toLowerCase(),
                     cls: (el.className||'').toString().slice(0,40),
                     text: (el.textContent||'').replace(/\\s+/g,' ').trim().slice(0,60)};
        }
    });
    return {barTop: Math.round(barTop), barH: Math.round(bar.getBoundingClientRect().height),
            atBottom: Math.abs(window.scrollY - (document.documentElement.scrollHeight - window.innerHeight)) < 2,
            docH: Math.round(document.documentElement.scrollHeight),
            hOverflow: document.documentElement.scrollWidth - window.innerWidth,
            worst: worst};
}"""

report = {"console_errors": [], "checks": {}, "tabs": {}}

srv = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT)], cwd=str(ROOT),
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1.2)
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

        # ---- 칩 페이드: 초기 상태 (오른쪽에 더 있음)
        chips = page.evaluate("""() => {
            const c = document.querySelector('#industryChips');
            const cs = getComputedStyle(c);
            return {fadeClass: c.classList.contains('fade-r'),
                    padRight: cs.paddingRight,
                    scrollable: c.scrollWidth - c.clientWidth > 4,
                    mask: cs.webkitMaskImage || cs.maskImage};
        }""")
        page.screenshot(path=str(OUT / "1_chips.png"), clip={"x": 0, "y": 430, "width": 390, "height": 200})

        # 끝까지 스크롤하면 페이드가 꺼지는지
        page.evaluate("() => { const c = document.querySelector('#industryChips'); c.scrollLeft = c.scrollWidth; }")
        page.wait_for_timeout(350)
        chips_end = page.evaluate("() => document.querySelector('#industryChips').classList.contains('fade-r')")
        page.evaluate("() => { const c = document.querySelector('#industryChips'); c.scrollLeft = 0; }")
        page.wait_for_timeout(250)
        report["checks"]["4_chips"] = {"initial": chips, "fadeOffAtEnd": (chips_end is False)}

        # ---- 카드 생성 -> 결과 화면
        page.fill('#memo', '오늘 딸기라떼 신메뉴 나왔어요')
        page.click('#makeBtn')
        page.wait_for_timeout(1400)

        # ---- 2) 발행 버튼/안내 (시연 모드)
        page.evaluate("document.querySelector('.publish').scrollIntoView({block:'center'})")
        page.wait_for_timeout(500)
        report["checks"]["2_publish_demo"] = page.evaluate("""() => {
            const b = document.querySelector('#publishBtn'), n = document.querySelector('#pubNote');
            const cs = getComputedStyle(n);
            return {btn: b.textContent.trim(), note: n.textContent.trim(),
                    noteColor: cs.color, noteBg: cs.backgroundColor,
                    demoClass: n.classList.contains('demo'),
                    pill: document.querySelector('#demoPillText').textContent.trim()};
        }""")
        page.screenshot(path=str(OUT / "2_publish.png"))
        page.evaluate("window.scrollTo(0,0)")
        page.wait_for_timeout(300)

        # ---- 6) 2단계 제목/안내
        page.click('#tabbar button[data-go="make"]')
        page.wait_for_timeout(400)
        report["checks"]["6_photo_step"] = page.evaluate("""() => {
            const secs = [...document.querySelectorAll('#view-studio .sec h2')].map(h => h.textContent.trim());
            const note = document.querySelector('#mediaNoteVideo');
            const input = document.querySelector('#mediaInput');
            return {headers: secs, videoNote: note && note.textContent.trim(),
                    accept: input.getAttribute('accept'),
                    uploadLabel: document.querySelector('label[for=mediaInput]').textContent.trim()};
        }""")
        page.evaluate("document.querySelectorAll('#view-studio .sec')[1].scrollIntoView({block:'start'})")
        page.wait_for_timeout(400)
        page.screenshot(path=str(OUT / "6_photo_step.png"))

        # ---- 5) 캘린더 주간 라벨
        page.click('#tabbar button[data-go="calendar"]')
        page.wait_for_timeout(600)
        report["checks"]["5_calendar"] = page.evaluate("""() => {
            const t = document.querySelector('#calTitle').textContent.trim();
            const days = [...document.querySelectorAll('#calGrid .cal-day .d')].map(d => d.textContent);
            return {title: t, firstDay: days[0], lastDay: days[6],
                    oldPattern: /째\\s*주/.test(t)};
        }""")
        page.screenshot(path=str(OUT / "5_calendar.png"), clip={"x": 0, "y": 0, "width": 390, "height": 470})

        # ---- 3) 이 앱에 대해 문장/클리핑
        page.click('#tabbar button[data-go="setup"]')
        page.wait_for_timeout(500)
        about = page.evaluate("""() => {
            const h = [...document.querySelectorAll('#view-setup .note')].find(n => n.textContent.includes('SNS부스트 v3.2'));
            const cs = getComputedStyle(h);
            return {text: h.textContent.replace(/\\s+/g,' ').trim(),
                    maxHeight: cs.maxHeight, overflow: cs.overflow, lineClamp: cs.webkitLineClamp,
                    wordBreak: cs.wordBreak, clipped: h.scrollHeight - h.clientHeight > 1};
        }""")
        report["checks"]["3_about"] = about
        page.evaluate("""() => {
            const h = [...document.querySelectorAll('#view-setup .note')].find(n => n.textContent.includes('SNS부스트 v3.2'));
            h.scrollIntoView({block:'center'});
        }""")
        page.wait_for_timeout(400)
        page.screenshot(path=str(OUT / "3_about.png"))

        # ---- 1) 5개 화면 하단 가림 측정 + 스크린샷
        for tab in TABS:
            page.click(f'#tabbar button[data-go="{tab}"]')
            page.wait_for_timeout(600)
            page.screenshot(path=str(OUT / f"t_{tab}_top.png"))
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(600)
            report["tabs"][tab] = page.evaluate(OVERLAP_JS)
            page.screenshot(path=str(OUT / f"t_{tab}_bottom.png"))

        # ---- 2-b) 자동발행 ON 상태에서는 OK 바로 발행 유지
        page2 = ctx.new_page()
        page2.goto(f"http://127.0.0.1:{PORT}/index.html", wait_until="domcontentloaded")
        page2.evaluate("""() => localStorage.setItem('sb3.link', JSON.stringify({
            server: 'https://snsboost.example.workers.dev',
            accounts: {threads: {connected: true, username: 'my_shop'}, instagram: null},
            tokens: {threads: {token: '', user: '', username: ''}, instagram: {token: '', user: '', username: ''}},
            health: {ok: true}
        }))""")
        page2.reload(wait_until="networkidle")
        page2.wait_for_timeout(900)
        if page2.locator('#obSkip').is_visible():
            page2.click('#obSkip')
            page2.wait_for_timeout(300)
        page2.fill('#memo', '라이브 모드 점검')
        page2.click('#makeBtn')
        page2.wait_for_timeout(1200)
        page2.evaluate("document.querySelector('.publish').scrollIntoView({block:'center'})")
        page2.wait_for_timeout(500)
        report["checks"]["2_publish_live"] = page2.evaluate("""() => {
            const b = document.querySelector('#publishBtn'), n = document.querySelector('#pubNote');
            return {btn: b.textContent.trim(), note: n.textContent.trim(),
                    demoClass: n.classList.contains('demo'),
                    pill: document.querySelector('#demoPillText').textContent.trim()};
        }""")
        page2.screenshot(path=str(OUT / "2_publish_live.png"))
        browser.close()
finally:
    srv.terminate()

print(json.dumps(report, ensure_ascii=False, indent=1))
