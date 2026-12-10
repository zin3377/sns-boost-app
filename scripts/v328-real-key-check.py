#!/usr/bin/env python3
"""SNS부스트 v3.2.8 · 실제 Gemini 키로 끝까지 확인 (키는 환경변수 GEMINI_API_KEY 로만 받는다).

  · 연결 테스트 → 실제 Google 응답으로 '연결됨 · gemini-3.5-flash'
  · 샘플 사진으로 AI 생성 → 결과 화면 · 엔진 배지 'Gemini AI 생성' (gemini-3.5-flash)
  · 콘솔 에러 0건
키 값은 화면·출력·파일에 남기지 않는다.

LD_LIBRARY_PATH=/workspace/.libs/root/usr/lib/x86_64-linux-gnu python3 scripts/v328-real-key-check.py
"""
import functools
import http.server
import json
import os
import socketserver
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(os.environ.get("V328_OUT", "/workspace/tmp-gemini-test/v328"))
OUT.mkdir(parents=True, exist_ok=True)
PORT = 8897
KEY = os.environ.get("GEMINI_API_KEY", "")
if not KEY:
    raise SystemExit("GEMINI_API_KEY not in environment")

from playwright.sync_api import sync_playwright


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


handler = functools.partial(Quiet, directory=str(ROOT))
socketserver.TCPServer.allow_reuse_address = True
httpd = socketserver.TCPServer(("127.0.0.1", PORT), handler)
threading.Thread(target=httpd.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{PORT}"
report = {"checks": {}}

with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                        is_mobile=True, has_touch=True, locale="ko-KR")
    pg = ctx.new_page()
    errs = []
    pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    pg.on("pageerror", lambda e: errs.append("pageerror: " + str(e)))
    reqs = []
    pg.on("request", lambda r: reqs.append(r.url.split("/models/")[1].split(":")[0])
          if "generativelanguage.googleapis.com/v1beta/models/" in r.url else None)

    pg.goto(BASE + "/index.html", wait_until="networkidle")
    time.sleep(1.3)
    if pg.locator("#obSkip").count():
        try:
            pg.locator("#obSkip").click(timeout=2000)
        except Exception:
            pass
    time.sleep(0.6)

    # 1) 설정 · 실제 키 저장 + 연결 테스트
    pg.locator("#tabbar button[data-go=setup]").click()
    pg.wait_for_selector("#geminiKey", state="visible", timeout=8000)
    pg.locator("#geminiKey").scroll_into_view_if_needed()
    pg.locator("#geminiKey").fill(KEY)
    pg.locator("#geminiTest").click()
    pg.wait_for_timeout(9000)
    st = pg.evaluate("""() => ({
      state: document.querySelector('#geminiState').textContent.replace(/\\s+/g,' ').trim(),
      cls: document.querySelector('#geminiState').className })""")
    pg.locator("#geminiState").scroll_into_view_if_needed()
    pg.screenshot(path=str(OUT / "REAL_connect.png"))
    report["checks"]["connect"] = st

    # 2) 스튜디오 · 샘플 사진 + 메모로 AI 생성
    pg.locator("#tabbar button[data-go=make]").click()
    pg.wait_for_timeout(600)
    pg.locator("#sampleRow button.sample").first.click()
    pg.wait_for_timeout(1200)
    try:
        pg.locator("#store").fill("달콤한 오후")
    except Exception:
        pass
    pg.locator("#memo").fill("오늘 딸기라떼 1+1 행사")
    pg.locator("#makeBtn").click()
    for _ in range(45):
        pg.wait_for_timeout(1000)
        done = pg.evaluate("""() => {
          const s = document.querySelector('.screen.on');
          return !!s && s.id === 'screen-result'; }""")
        if done:
            break
    pg.wait_for_timeout(1200)
    res = pg.evaluate("""() => ({
      screen: (document.querySelector('.screen.on') || {}).id,
      badgeText: (document.querySelector('#engineBadgeText') || {}).textContent || null,
      badgeSub: (document.querySelector('#engineBadgeSub') || {}).textContent || null,
      engine: (window.S && window.S.result) ? window.S.result.engine : null,
      model: (window.S && window.S.result) ? window.S.result.model : null,
      vision: (window.S && window.S.result) ? !!window.S.result.vision : null,
      note: (document.querySelector('#visionNote') || {}).textContent || '',
      resultChars: (document.querySelector('#screen-result') || {textContent: ''}).textContent.replace(/\\s+/g, ' ').trim().length })""")
    pg.screenshot(path=str(OUT / "REAL_result.png"))
    res["requests"] = reqs[:]
    res["errors"] = errs
    report["checks"]["generate"] = res
    ctx.close()
    b.close()

httpd.shutdown()

c = report["checks"]["connect"]
g = report["checks"]["generate"]
ok = ("연결됨" in c["state"] and "gemini-3.5-flash" in c["state"]
      and g["screen"] == "screen-result" and g["badgeText"] == "Gemini AI 생성"
      and "gemini-3.5-flash" in (g["badgeSub"] or "")
      and not [e for e in g["errors"] if "Failed to load resource" not in e])
report["pass"] = bool(ok)
print(json.dumps(report, ensure_ascii=False, indent=1))
sys.exit(0 if ok else 1)
