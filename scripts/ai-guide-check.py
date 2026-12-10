#!/usr/bin/env python3
"""SNS부스트 v3.2.4 · 설정 탭 '무료 AI 키 1분 발급 안내' 접이식 안내 + 버전 표기 검수.

LD_LIBRARY_PATH=/workspace/.libs/root/usr/lib/x86_64-linux-gnu python3 scripts/ai-guide-check.py [outdir]
"""
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/workspace/_ai_guide")
OUT.mkdir(parents=True, exist_ok=True)
PORT = 8801

from playwright.sync_api import sync_playwright

report = {"console_errors": [], "checks": {}}

srv = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT)], cwd=str(ROOT),
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1.2)

FRAME_JS = """() => {
    const secs = [...document.querySelectorAll('#view-setup .sec')];
    const b = secs.find(s => s.textContent.includes('AI 엔진'));
    if (!b) return false;
    window.scrollTo(0, Math.max(0, b.getBoundingClientRect().top + window.scrollY - 10));
    document.querySelector('#toast').classList.remove('on');
    return true;
}"""


def open_setup(page, base, wait_toast=True):
    page.goto(f"{base}/index.html", wait_until="networkidle")
    page.wait_for_timeout(700)
    if page.locator("#obSkip").is_visible():
        page.click("#obSkip")
        if wait_toast:
            page.wait_for_timeout(2400)
    page.click('#tabbar button[data-go="setup"]')
    page.wait_for_timeout(500)
    page.evaluate(FRAME_JS)
    page.wait_for_timeout(350)


try:
    with sync_playwright() as p:
        browser = p.chromium.launch()

        # ---------- 390 x 844 ----------
        ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                  is_mobile=True, has_touch=True, locale="ko-KR")
        page = ctx.new_page()
        page.on("console", lambda m: report["console_errors"].append(m.text)
                if m.type == "error" else None)
        page.on("pageerror", lambda e: report["console_errors"].append("pageerror: " + str(e)))
        base = f"http://127.0.0.1:{PORT}"
        open_setup(page, base)

        # 버전 표기 일치 (v3.2.4)
        report["checks"]["version_ui"] = page.evaluate("""async () => {
            const badge = document.querySelector('.brand-name i');
            const about = [...document.querySelectorAll('#view-setup .note b')].map(b => b.textContent.trim());
            const helpBadge = document.querySelector('#helpModal .soft-badge');
            const mani = await (await fetch('manifest.json')).json();
            return {header: badge.textContent.trim(), title: document.title,
                    aboutBadges: about, helpBadge: helpBadge.textContent.trim(),
                    manifestName: mani.name,
                    swConst: (await (await fetch('sw.js')).text()).match(/snsboost-v[0-9.]+/)[0]};
        }""")

        # 스튜디오 탭에는 안내 카드가 없어야 함 (정정 지시)
        report["checks"]["studio_clean"] = page.evaluate(
            "() => !document.querySelector('#view-studio .ai-guide')")

        # 1) 접힌 상태
        report["checks"]["collapsed"] = page.evaluate("""() => {
            const d = document.querySelector('#aiGuide');
            const s = d.querySelector('summary');
            const r = s.getBoundingClientRect();
            return {open: d.open, summaryText: s.textContent.replace(/\\s+/g,' ').trim(),
                    summaryH: Math.round(r.height), chip: d.querySelector('#aiGuideChip').textContent.trim(),
                    cardH: Math.round(d.getBoundingClientRect().height),
                    inSetup: !!d.closest('#view-setup'),
                    aboveInput: d.getBoundingClientRect().bottom <= document.querySelector('#geminiKey').getBoundingClientRect().top + 1};
        }""")
        page.screenshot(path=str(OUT / "390_collapsed.png"))

        # 2) 펼친 상태
        page.click("#aiGuide summary")
        page.wait_for_timeout(450)
        page.evaluate("() => document.querySelector('#toast').classList.remove('on')")
        report["checks"]["expanded"] = page.evaluate("""() => {
            const d = document.querySelector('#aiGuide');
            const a = d.querySelector('.ag-cta');
            const steps = [...d.querySelectorAll('.ag-steps li')].map(li => li.textContent.replace(/\\s+/g,' ').trim());
            const r = d.getBoundingClientRect();
            return {open: d.open, href: a.href, target: a.target, rel: a.rel,
                    steps, note: d.querySelector('.ag-note').textContent.replace(/\\s+/g,' ').trim(),
                    boxH: Math.round(r.height), btnVisible: a.getBoundingClientRect().height > 10};
        }""")
        page.screenshot(path=str(OUT / "390_expanded.png"))

        # 3) 잘못된 키 → 거부
        page.fill("#geminiKey", "hello")
        page.click("#geminiSave")
        page.wait_for_timeout(300)
        report["checks"]["invalid_key"] = page.evaluate(
            "() => ({toast: (document.querySelector('#toast')||{}).textContent||'', saved: localStorage.getItem('sb2.gemini')})")

        # 4) 정상 키 저장
        page.fill("#geminiKey", "AIzaSyTESTONLY0000000000000000000000000")
        page.click("#geminiSave")
        page.wait_for_timeout(500)
        report["checks"]["saved"] = page.evaluate("""() => {
            const st = document.querySelector('#geminiState');
            return {ls: localStorage.getItem('sb2.gemini'),
                    stateText: st.textContent.replace(/\\s+/g,' ').trim(),
                    chip: document.querySelector('#aiGuideChip').textContent.trim(),
                    inputCleared: document.querySelector('#geminiKey').value === '',
                    inputType: document.querySelector('#geminiKey').type};
        }""")
        page.evaluate("() => document.querySelector('#toast').classList.remove('on')")
        page.screenshot(path=str(OUT / "390_saved.png"))

        # 5) 새로고침 유지
        page.reload(wait_until="networkidle")
        page.wait_for_timeout(700)
        if page.locator("#obSkip").is_visible():
            page.click("#obSkip")
            page.wait_for_timeout(300)
        page.click('#tabbar button[data-go="setup"]')
        page.wait_for_timeout(450)
        report["checks"]["after_reload"] = page.evaluate("""() => ({
            chip: document.querySelector('#aiGuideChip').textContent.trim(),
            stateText: document.querySelector('#geminiState').textContent.replace(/\\s+/g,' ').trim(),
            guideOpen: document.querySelector('#aiGuide').open,
            studioHasGuide: !!document.querySelector('#view-studio .ai-guide')})""")

        # 6) 삭제 → 칩 되돌아감
        page.locator("#geminiDel").scroll_into_view_if_needed()
        page.click("#geminiDel")
        page.wait_for_timeout(450)
        report["checks"]["deleted"] = page.evaluate("""() => ({
            ls: localStorage.getItem('sb2.gemini'),
            chip: document.querySelector('#aiGuideChip').textContent.trim(),
            stateText: document.querySelector('#geminiState').textContent.replace(/\\s+/g,' ').trim()})""")

        # 7) 하단 바 겹침 · 오버플로 (펼친 상태 · 맨 아래)
        page.evaluate("() => { document.querySelector('#aiGuide').open = true; }")
        page.wait_for_timeout(300)
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(500)
        report["checks"]["overlap_390"] = page.evaluate("""() => {
            const bar = document.querySelector('#tabbar');
            const barTop = bar.getBoundingClientRect().top;
            const cy = window.innerHeight;
            let worst = null;
            document.querySelectorAll('#view-setup *').forEach(el => {
                const r = el.getBoundingClientRect();
                if (r.width < 4 || r.height < 2) return;
                if (r.bottom > cy + 2) return;
                const covered = Math.min(r.bottom, cy) - Math.max(r.top, barTop);
                if (covered > 1 && (!worst || covered > worst.covered)) {
                    worst = {covered: Math.round(covered), cls: (el.className||'').toString().slice(0,40),
                             text: (el.textContent||'').replace(/\\s+/g,' ').trim().slice(0,50)};
                }
            });
            return {barTop: Math.round(barTop), worst,
                    hOverflow: document.documentElement.scrollWidth - window.innerWidth};
        }""")
        page.screenshot(path=str(OUT / "390_bottom.png"))

        # 8) 테마 3종 (펼친 상태 · AI 안내 영역)
        report["checks"]["themes"] = {}
        for th in ["cream", "white", "dark"]:
            page.evaluate(f"() => document.documentElement.setAttribute('data-theme','{th}')")
            page.wait_for_timeout(250)
            page.evaluate(FRAME_JS)
            page.wait_for_timeout(250)
            report["checks"]["themes"][th] = page.evaluate("""() => {
                const d = document.querySelector('#aiGuide');
                const a = d.querySelector('.ag-cta');
                const cs = getComputedStyle(a), ds = getComputedStyle(d);
                return {open: d.open, ctaBg: cs.backgroundColor, ctaColor: cs.color,
                        border: ds.borderColor, stepsColor: getComputedStyle(d.querySelector('.ag-step')).color};
            }""")
            page.screenshot(path=str(OUT / f"390_theme_{th}.png"))
        page.evaluate("() => document.documentElement.setAttribute('data-theme','cream')")
        ctx.close()

        # ---------- 320px ----------
        ctx2 = browser.new_context(viewport={"width": 320, "height": 700}, device_scale_factor=2,
                                   is_mobile=True, has_touch=True, locale="ko-KR")
        p2 = ctx2.new_page()
        p2.on("console", lambda m: report["console_errors"].append("320: " + m.text)
              if m.type == "error" else None)
        p2.on("pageerror", lambda e: report["console_errors"].append("320 pageerror: " + str(e)))
        open_setup(p2, base)
        report["checks"]["narrow_320_collapsed"] = p2.evaluate("""() => {
            const d = document.querySelector('#aiGuide');
            const s = d.querySelector('summary');
            const tx = s.querySelector('.ag-txt');
            return {summaryH: Math.round(s.getBoundingClientRect().height),
                    truncated: tx.scrollWidth > tx.clientWidth + 1,
                    hOverflow: document.documentElement.scrollWidth - window.innerWidth};
        }""")
        p2.screenshot(path=str(OUT / "320_collapsed.png"))
        p2.click("#aiGuide summary")
        p2.wait_for_timeout(450)
        p2.evaluate("() => document.querySelector('#toast').classList.remove('on')")
        report["checks"]["narrow_320_expanded"] = p2.evaluate("""() => {
            const d = document.querySelector('#aiGuide');
            const a = d.querySelector('.ag-cta');
            return {open: d.open, boxH: Math.round(d.getBoundingClientRect().height),
                    hOverflow: document.documentElement.scrollWidth - window.innerWidth,
                    ctaW: Math.round(a.getBoundingClientRect().width),
                    textOverflow: d.scrollWidth - d.clientWidth};
        }""")
        p2.screenshot(path=str(OUT / "320_expanded.png"))
        ctx2.close()
        browser.close()
finally:
    srv.terminate()

print(json.dumps(report, ensure_ascii=False, indent=1))
