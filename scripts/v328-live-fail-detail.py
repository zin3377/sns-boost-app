#!/usr/bin/env python3
"""SNS부스트 v3.2.8 · 라이브에서 '연결 실패 사유' 표시 확인 (API 404 목 — 실제 키 호출 없음)."""
import json
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = "https://zin3377.github.io/sns-boost-app/"
OUT = Path("/workspace/tmp-gemini-test/v328")
NF = {"error": {"code": 404, "status": "NOT_FOUND",
                "message": "models/gemini-3.5-flash is not found for API version v1beta"}}

with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                        is_mobile=True, has_touch=True, locale="ko-KR")
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append("pageerror: " + str(e)))
    pg.route("https://generativelanguage.googleapis.com/**",
             lambda r: r.fulfill(status=404, content_type="application/json", body=json.dumps(NF)))
    pg.goto(URL + "?cb=" + str(int(time.time())), wait_until="networkidle")
    time.sleep(2.0)
    if pg.locator("#obSkip").count():
        try:
            pg.locator("#obSkip").click(timeout=2500)
        except Exception:
            pass
    time.sleep(0.7)
    pg.locator("#tabbar button[data-go=setup]").click()
    pg.wait_for_selector("#geminiKey", state="visible", timeout=9000)
    pg.locator("#geminiKey").scroll_into_view_if_needed()
    pg.locator("#geminiKey").fill("AQ.TestDummyKey1234567890abcd")
    pg.locator("#geminiTest").click()
    pg.wait_for_timeout(2500)
    pg.locator("#geminiState").scroll_into_view_if_needed()
    time.sleep(0.4)
    pg.screenshot(path=str(OUT / "LIVE_fail_detail.png"))
    d = pg.evaluate("""() => ({
      state: document.querySelector('#geminiState').textContent.replace(/\\s+/g,' ').trim(),
      cls: document.querySelector('#geminiState').className,
      detailShown: !!document.querySelector('#geminiState .ai-detail') })""")
    d["pageerrors"] = errs
    print(json.dumps(d, ensure_ascii=False, indent=1))
    ctx.close()
    b.close()
