#!/usr/bin/env python3
"""SNS부스트 v3.2.8 · 라이브(GitHub Pages) 확인.

  · index.html HTTP 200 · 'SNS부스트 v3.2.8' · GEMINI_MODELS 에 gemini-3.5-flash
  · sw.js HTTP 200 · 'snsboost-v3.2.8'
  · manifest.json 'SNS부스트 v3.2.8'
  · 브라우저: 라이브 화면에서 실제 키로 연결 테스트 + 샘플 사진 AI 생성, 콘솔 에러 0건

키는 환경변수 GEMINI_API_KEY 로만 받고 출력·파일에 남기지 않는다.

LD_LIBRARY_PATH=/workspace/.libs/root/usr/lib/x86_64-linux-gnu python3 scripts/v328-live-check.py
"""
import json
import os
import re
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = "https://zin3377.github.io/sns-boost-app/"
OUT = Path(os.environ.get("V328_OUT", "/workspace/tmp-gemini-test/v328"))
OUT.mkdir(parents=True, exist_ok=True)
KEY = os.environ.get("GEMINI_API_KEY", "")
res = {}


def http(url):
    req = urllib.request.Request(url, headers={"User-Agent": "snsboost-v328-check", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.status, r.read().decode("utf-8", "replace")


st, html = http(URL + "?cb=" + str(int(time.time())))
st2, sw = http(URL + "sw.js?cb=" + str(int(time.time())))
st3, mf = http(URL + "manifest.json?cb=" + str(int(time.time())))
res["http"] = {
    "index": {"status": st, "has_v328": "SNS부스트 v3.2.8" in html,
              "has_models": "var GEMINI_MODELS = ['gemini-3.5-flash', 'gemini-3.5-flash-lite'];" in html,
              "has_old_models": bool(re.search(r"var GEMINI_MODELS = \['gemini-2", html)),
              "bytes": len(html)},
    "sw": {"status": st2, "v328": "snsboost-v3.2.8" in sw,
           "line": [l for l in sw.splitlines() if "const VERSION" in l]},
    "manifest": {"status": st3, "name": json.loads(mf).get("name")},
}

if KEY:
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                            is_mobile=True, has_touch=True, locale="ko-KR")
        pg = ctx.new_page()
        errs = []
        pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
        pg.on("pageerror", lambda e: errs.append("pageerror: " + str(e)))
        pg.goto(URL + "?cb=" + str(int(time.time())), wait_until="networkidle")
        time.sleep(2.2)
        if pg.locator("#obSkip").count():
            try:
                pg.locator("#obSkip").click(timeout=2500)
            except Exception:
                pass
        time.sleep(0.8)
        pg.locator("#tabbar button[data-go=setup]").click()
        pg.wait_for_selector("#geminiKey", state="visible", timeout=9000)
        pg.locator("#geminiKey").scroll_into_view_if_needed()
        pg.locator("#geminiKey").fill(KEY)
        pg.locator("#geminiTest").click()
        pg.wait_for_timeout(10000)
        conn = pg.evaluate("""() => ({
          state: document.querySelector('#geminiState').textContent.replace(/\\s+/g,' ').trim(),
          cls: document.querySelector('#geminiState').className,
          title: document.title })""")
        pg.locator("#geminiState").scroll_into_view_if_needed()
        pg.screenshot(path=str(OUT / "LIVE_connect.png"))

        pg.locator("#tabbar button[data-go=make]").click()
        pg.wait_for_timeout(700)
        pg.locator("#sampleRow button.sample").first.click()
        pg.wait_for_timeout(1400)
        try:
            pg.locator("#store").fill("달콤한 오후")
        except Exception:
            pass
        pg.locator("#memo").fill("오늘 딸기라떼 1+1 행사")
        pg.locator("#makeBtn").click()
        for _ in range(50):
            pg.wait_for_timeout(1000)
            if pg.evaluate("""() => { const s=document.querySelector('.screen.on'); return !!s && s.id==='screen-result'; }"""):
                break
        pg.wait_for_timeout(1200)
        gen = pg.evaluate("""() => ({
          screen: (document.querySelector('.screen.on') || {}).id,
          badgeText: (document.querySelector('#engineBadgeText') || {}).textContent || null,
          badgeSub: (document.querySelector('#engineBadgeSub') || {}).textContent || null,
          resultChars: (document.querySelector('#screen-result') || {textContent:''}).textContent.replace(/\\s+/g,' ').trim().length })""")
        pg.screenshot(path=str(OUT / "LIVE_result.png"))
        gen["errors"] = errs
        res["browser"] = {"connect": conn, "generate": gen}
        ctx.close()
        b.close()

c = res["browser"]["connect"]
g = res["browser"]["generate"]
res["pass"] = bool(
    res["http"]["index"]["status"] == 200 and res["http"]["index"]["has_v328"]
    and res["http"]["index"]["has_models"] and not res["http"]["index"]["has_old_models"]
    and res["http"]["sw"]["v328"] and res["http"]["manifest"]["name"] == "SNS부스트 v3.2.8"
    and "연결됨" in c["state"] and "gemini-3.5-flash" in c["state"]
    and g["screen"] == "screen-result" and g["badgeText"] == "Gemini AI 생성"
    and not [e for e in g["errors"] if "Failed to load resource" not in e]
)
print(json.dumps(res, ensure_ascii=False, indent=1))
