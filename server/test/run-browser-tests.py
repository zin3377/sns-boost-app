#!/usr/bin/env python3
"""
서버 단위 테스트를 Node 없이 Chromium(Playwright)에서 돌리는 러너.

  python3 test/run-browser-tests.py

test/worker.test.mjs 는 표준 node:test 파일입니다. 이 스크립트는 그 파일의
import 문만 떼어내고, 같은 이름의 최소 shim(test / assert)을 넣어 브라우저에서
그대로 실행합니다. Node가 있는 환경에서는 `npm test`(node --test)를 쓰세요.
"""
import http.server
import json
import pathlib
import re
import socketserver
import sys
import threading

ROOT = pathlib.Path(__file__).resolve().parent.parent   # server/
TEST_FILE = ROOT / "test" / "worker.test.mjs"

SHIM = r"""
/* ---- 브라우저용 최소 shim ---- */
const __tests = [];
let __before = null;
let __after = null;
function test(name, fn) { __tests.push({ name, fn }); }
test.before = (fn) => { __before = fn; };
test.after = (fn) => { __after = fn; };
const __fail = (msg) => { throw new Error(msg); };
const assert = {
  equal(a, b, m) { if (a != b) __fail((m ? m + ': ' : '') + 'expected ' + JSON.stringify(b) + ' but got ' + JSON.stringify(a)); },
  notEqual(a, b, m) { if (a == b) __fail((m ? m + ': ' : '') + 'expected values to differ, both ' + JSON.stringify(a)); },
  deepEqual(a, b, m) { if (JSON.stringify(a) !== JSON.stringify(b)) __fail((m ? m + ': ' : '') + 'deepEqual failed\n' + JSON.stringify(a) + '\n!==\n' + JSON.stringify(b)); },
  ok(v, m) { if (!v) __fail((m ? m + ': ' : '') + 'expected truthy, got ' + JSON.stringify(v)); },
  match(value, re, m) { if (!re.test(String(value))) __fail((m ? m + ': ' : '') + JSON.stringify(String(value)) + ' does not match ' + re); },
};
const __worker = await import('/src/worker.js');
const workerFetch = __worker.fetch;
const workerScheduled = __worker.scheduled;
const safeReturnUrl = __worker.safeReturnUrl;
const clampText = __worker.clampText;
const normalizeTargets = __worker.normalizeTargets;
const publicAccounts = __worker.publicAccounts;
const __setSleepForTests = __worker.__setSleepForTests;
/* ---- shim 끝 ---- */
"""


def build_script() -> str:
    src = TEST_FILE.read_text(encoding="utf-8")
    # import 문(한 줄·여러 줄) 제거
    src = re.sub(r"^import[\s\S]*?from\s+'[^']+';\s*$", "", src, flags=re.MULTILINE)
    src = src.replace("'use strict';", "")
    body = SHIM + "\n" + src + r"""

;(async () => {
  const results = [];
  try { if (__before) await __before(); } catch (e) { results.push({ name: 'before', ok: false, error: String(e && e.message || e) }); }
  for (const t of __tests) {
    try {
      await t.fn();
      results.push({ name: t.name, ok: true });
    } catch (e) {
      results.push({ name: t.name, ok: false, error: String(e && e.stack || e) });
    }
  }
  try { if (__after) await __after(); } catch (e) { /* noop */ }
  window.__done = { results };
})();
"""
    return body


HTML = """<!doctype html><meta charset="utf-8"><title>worker tests</title>
<pre id="out">running…</pre>
<script type="module">
%s
</script>
"""


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def log_message(self, *args):  # 조용히
        pass


def main() -> int:
    script = build_script()
    html = HTML % script

    (ROOT / "_tests.html").write_text(html, encoding="utf-8")
    httpd = socketserver.TCPServer(("127.0.0.1", 0), Handler)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    from playwright.sync_api import sync_playwright

    failures = 0
    total = 0
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.goto(f"http://127.0.0.1:{port}/_tests.html")
        try:
            page.wait_for_function("window.__done", timeout=120000)
            data = page.evaluate("window.__done")
        except Exception as exc:  # noqa: BLE001
            print("테스트 실행 실패:", exc)
            print("\n".join(errors[-5:]))
            browser.close()
            httpd.shutdown()
            return 2
        for item in data["results"]:
            total += 1
            if item["ok"]:
                print(f"ok   {item['name']}")
            else:
                failures += 1
                print(f"FAIL {item['name']}")
                for line in (item['error'] or '').splitlines():
                    print(f"     {line}")
        browser.close()
    httpd.shutdown()
    (ROOT / "_tests.html").unlink(missing_ok=True)

    print(f"\n{total - failures}/{total} passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
