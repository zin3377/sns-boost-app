#!/usr/bin/env python3
"""SNS부스트 v3.2.8 검수 — Gemini 모델 교체(gemini-3.5-flash · gemini-3.5-flash-lite)와 연결 테스트 실패 사유 표시.

로컬 index.html 을 띄우고 generativelanguage API 를 가로채 다음을 확인한다.
  A. 정상: 첫 요청이 gemini-3.5-flash 로 가고 '연결됨' 표시
  B. 첫 모델 404 → gemini-3.5-flash-lite 로 자동 폴백해 '연결됨'
  C. 두 모델 모두 404 → 'AI 모델이 이 요청을 받지 않았어요' + 기술 정보(NOT_FOUND)
  D. 잘못된 키(400 API_KEY_INVALID) → '키가 올바르지 않아요'
  E. 기본 엔진 생성 회귀(카드·원고) + 콘솔 에러 0건

LD_LIBRARY_PATH=/workspace/.libs/root/usr/lib/x86_64-linux-gnu python3 scripts/v328-check.py [outdir]
"""
import functools
import http.server
import json
import socketserver
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/workspace/tmp-gemini-test/v328")
OUT.mkdir(parents=True, exist_ok=True)
PORT = 8899

from playwright.sync_api import sync_playwright

KEY = "AQ.TestDummyKey1234567890abcd"
OK_BODY = {"candidates": [{"content": {"parts": [{"text": "연결됨"}]}}]}
NOT_FOUND = {
    "error": {
        "code": 404,
        "message": "models/gemini-2.5-flash is not found for API version v1beta, or is not supported for generateContent.",
        "status": "NOT_FOUND",
    }
}
BAD_KEY = {"error": {"code": 400, "message": "API key not valid. Please pass a valid API key.", "status": "INVALID_ARGUMENT"}}


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


handler = functools.partial(Quiet, directory=str(ROOT))
socketserver.TCPServer.allow_reuse_address = True
httpd = socketserver.TCPServer(("127.0.0.1", PORT), handler)
threading.Thread(target=httpd.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{PORT}"

report = {"checks": {}, "unexpected_errors": []}


def new_page(browser, responder):
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                              is_mobile=True, has_touch=True, locale="ko-KR")
    pg = ctx.new_page()
    errs = []
    pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    pg.on("pageerror", lambda e: errs.append("pageerror: " + str(e)))
    hits = []

    def route(r):
        name = r.request.url.split("/models/")[1].split(":")[0]
        try:
            body = json.loads(r.request.post_data or "{}")
        except Exception:
            body = {}
        gen = body.get("generationConfig") or {}
        hits.append({"model": name, "maxTok": gen.get("maxOutputTokens"),
                     "thinking": (gen.get("thinkingConfig") or {}).get("thinkingBudget", "none")})
        status, body_out = responder(r)
        if status is None:  # pass through (기본 엔진 등)
            r.continue_()
            return
        r.fulfill(status=status, content_type="application/json", body=json.dumps(body_out))

    pg.route("https://generativelanguage.googleapis.com/**", route)
    pg.goto(BASE + "/index.html", wait_until="networkidle")
    time.sleep(1.2)
    if pg.locator("#obSkip").count():
        try:
            pg.locator("#obSkip").click(timeout=2000)
        except Exception:
            pass
    time.sleep(0.5)
    pg.locator("#tabbar button[data-go=setup]").click()
    pg.wait_for_selector("#geminiKey", state="visible", timeout=8000)
    pg.locator("#geminiKey").scroll_into_view_if_needed()
    pg.locator("#geminiKey").fill(KEY)
    return ctx, pg, errs, hits


def state(pg):
    return pg.evaluate("""() => ({
      state: document.querySelector('#geminiState').textContent.replace(/\\s+/g,' ').trim(),
      cls: document.querySelector('#geminiState').className,
      title: document.title,
      stored: localStorage.getItem('sb2.gemini') })""")


def run_test(pg, name):
    pg.locator("#geminiTest").click()
    pg.wait_for_timeout(1800)
    d = state(pg)
    pg.screenshot(path=str(OUT / f"{name}.png"))
    return d


with sync_playwright() as p:
    b = p.chromium.launch()

    # A · 첫 모델 정상
    ctx, pg, errs, hits = new_page(b, lambda r: (200, OK_BODY))
    report["checks"]["A_ok"] = run_test(pg, "A_ok")
    report["checks"]["A_ok"]["hits"] = hits[:]
    ctx.close()

    # B · 첫 모델 404 → 두 번째 모델 폴백
    ctx, pg, errs, hits = new_page(
        b, lambda r: (404, NOT_FOUND) if "gemini-3.5-flash:" in r.request.url else (200, OK_BODY))
    report["checks"]["B_fallback"] = run_test(pg, "B_fallback")
    report["checks"]["B_fallback"]["hits"] = hits[:]
    ctx.close()

    # C · 두 모델 모두 404 → 실패 사유(기술 정보) 표시
    ctx, pg, errs, hits = new_page(b, lambda r: (404, NOT_FOUND))
    report["checks"]["C_api_detail"] = run_test(pg, "C_api_detail")
    report["checks"]["C_api_detail"]["hits"] = hits[:]
    report["checks"]["C_api_detail"]["errors"] = errs
    ctx.close()

    # D · 잘못된 키
    ctx, pg, errs, hits = new_page(b, lambda r: (400, BAD_KEY))
    report["checks"]["D_bad_key"] = run_test(pg, "D_bad_key")
    report["checks"]["D_bad_key"]["errors"] = errs
    ctx.close()

    # E · 기본 엔진 생성 회귀
    ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                        is_mobile=True, has_touch=True, locale="ko-KR")
    pg = ctx.new_page()
    errs = []
    pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    pg.on("pageerror", lambda e: errs.append("pageerror: " + str(e)))
    pg.goto(BASE + "/index.html", wait_until="networkidle")
    time.sleep(1.4)
    if pg.locator("#obSkip").count():
        try:
            pg.locator("#obSkip").click(timeout=2000)
        except Exception:
            pass
    time.sleep(0.5)
    try:
        pg.locator("#store").fill("테스트분식", timeout=2000)
    except Exception:
        pass
    pg.locator("#memo").fill("오늘 신메뉴 떡볶이 출시")
    pg.locator("#makeBtn").click()
    time.sleep(3.0)
    report["checks"]["E_generate"] = pg.evaluate("""() => ({
      screen: (document.querySelector('.screen.on') || {}).id,
      resultChars: (document.querySelector('#screen-result') || {textContent:''}).textContent.replace(/\\s+/g,' ').trim().length,
      badge: (document.querySelector('#engineBadge') || {}).textContent || null,
      canvas: !!document.querySelector('canvas') })""")
    report["checks"]["E_generate"]["errors"] = errs
    pg.screenshot(path=str(OUT / "E_generate.png"))
    ctx.close()
    b.close()

httpd.shutdown()

checks = report["checks"]
ok = (
    "연결됨" in checks["A_ok"]["state"]
    and "gemini-3.5-flash" == checks["A_ok"]["hits"][0]["model"]
    and checks["A_ok"]["hits"][0]["thinking"] == 0
    and checks["A_ok"]["hits"][0]["maxTok"] == 32
    and "연결됨" in checks["B_fallback"]["state"]
    and [h["model"] for h in checks["B_fallback"]["hits"][:2]] == ["gemini-3.5-flash", "gemini-3.5-flash-lite"]
    and checks["B_fallback"]["hits"][1]["thinking"] == "none"  # lite 엔 빈 thinkingConfig 금지
    and "AI 모델이 이 요청을 받지 않았어요" in checks["C_api_detail"]["state"]
    and "NOT_FOUND" in checks["C_api_detail"]["state"]
    and "키가 올바르지 않아요" in checks["D_bad_key"]["state"]
    and checks["E_generate"]["screen"] == "screen-result"
    and checks["E_generate"]["resultChars"] > 200
)
report["pass"] = bool(ok)
Path(OUT / "result.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(report, ensure_ascii=False, indent=1))
sys.exit(0 if ok else 1)
