#!/usr/bin/env python3
"""SNS부스트 v3.2.5 · P0·P1·P2 + 회귀 자동 검수 (390×844 · 320, Playwright).

빈 localStorage 새 컨텍스트로 열어 항목별 결과를 JSON으로 찍고, 실패가 있으면 exit 1.
사용: LD_LIBRARY_PATH=/workspace/.libs/root/usr/lib/x86_64-linux-gnu python3 scripts/v325-check.py
"""
import subprocess, sys, time, json
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path('/workspace/work/snsboost-app')
PORT = 8822
OUT = Path('/workspace/browser')
OUT.mkdir(parents=True, exist_ok=True)
res = {"checks": {}, "errors": []}

J = """() => {
  const q = s => document.querySelector(s);
  const qa = s => [...document.querySelectorAll(s)];
  return {};
}"""


def run(width, tag, shots=True):
    srv = subprocess.Popen([sys.executable, '-m', 'http.server', str(PORT)], cwd=str(ROOT),
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.0)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            ctx = b.new_context(viewport={'width': width, 'height': 844}, device_scale_factor=2,
                                is_mobile=True, has_touch=True, locale='ko-KR')
            pg = ctx.new_page()
            errs = []
            pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
            pg.on('pageerror', lambda e: errs.append('pageerror: ' + str(e)))
            pg.goto(f'http://127.0.0.1:{PORT}/index.html', wait_until='networkidle')
            time.sleep(0.7)

            # P0-2 핵심 키워드 기본값
            pg.evaluate("document.querySelector('#obSkip').click()")
            time.sleep(0.4)
            kp = pg.evaluate("""() => ({
              value: document.querySelector('#keyPhrases').value,
              ls: localStorage.getItem('sb3.keyPhrases'),
              txt: document.querySelector('#kpTxt').textContent.trim(),
              allText: document.body.innerText.indexOf('테스트핵심') })""")
            pg.evaluate("document.querySelector('#kpToggle').click()")
            time.sleep(0.3)
            kp['emptyVisible'] = pg.evaluate("!document.querySelector('#kpEmpty').hidden")
            kp['emptyText'] = pg.inner_text('#kpEmpty')
            kp['inputVisible'] = pg.is_visible('#keyPhrases')
            res['checks'][f'{tag}_keyphrases'] = kp
            if shots:
                pg.screenshot(path=str(OUT / f'v325_{tag}_kp.png'))
            pg.evaluate("document.querySelector('#kpToggle').click()")
            time.sleep(0.2)

            # P2-9 동영상 안내
            res['checks'][f'{tag}_video_note'] = pg.inner_text('#mediaNoteVideo')

            # P1-7 토스트 CSS
            res['checks'][f'{tag}_toast_css'] = pg.evaluate(
                "getComputedStyle(document.querySelector('#toast')).bottom")

            # P1-6 칩 페이드
            res['checks'][f'{tag}_chips_fade'] = pg.evaluate("""() => {
              const el = document.querySelector('#industryChips'); const cs = getComputedStyle(el);
              return {cls: el.className, mask: (cs.maskImage || cs.webkitMaskImage || '').slice(0, 24),
                      sw: el.scrollWidth, cw: el.clientWidth}; }""")

            # 베이커리 결과 만들기
            pg.fill('#shopDesc', '매일 아침 구운 빵을 파는 동네 빵집이에요')
            time.sleep(0.3)
            pg.evaluate("""() => {document.querySelectorAll('#industryChips .chip').forEach(c=>{if(c.textContent.trim()==='베이커리')c.click();});}""")
            time.sleep(0.3)
            pg.fill('#memo', '주말 한정 크루아상 세트 30% 할인, 선착순 20개')
            time.sleep(0.2)
            res['checks'][f'{tag}_industry'] = pg.eval_on_selector('#industry', 'e=>e.value')
            pg.evaluate("document.querySelector('#makeBtn').click()")
            time.sleep(3.0)
            res['checks'][f'{tag}_result'] = pg.evaluate("""() => ({on: document.querySelector('#screen-result').classList.contains('on'),
                       chars: document.querySelector('#charCount').textContent,
                       copy: document.querySelector('#copyText').textContent.slice(0, 60)})""")

            # 캘린더 (주간)
            pg.evaluate("document.querySelector('#tabbar button[data-go=\"calendar\"]').click()")
            time.sleep(0.5)
            res['checks'][f'{tag}_week_label'] = pg.inner_text('#calAutofill')
            res['checks'][f'{tag}_empty_text'] = pg.evaluate("""() => {const e=document.querySelector('.cal-empty'); return e ? e.innerText : null;}""")
            pg.evaluate("document.querySelector('#calAutofill').click()")
            time.sleep(0.9)
            res['checks'][f'{tag}_toast_pos'] = pg.evaluate("""() => {const t=document.querySelector('#toast');
              const n=document.querySelector('#tabbar'); if(!t||!n) return null;
              const tr=t.getBoundingClientRect(), nr=n.getBoundingClientRect();
              return {text: t.textContent, on: t.classList.contains('on'), opacity: getComputedStyle(t).opacity,
                      toastBottom: Math.round(tr.bottom), navTop: Math.round(nr.top), aboveNav: tr.bottom <= nr.top + 2};}""")
            if shots:
                pg.screenshot(path=str(OUT / f'v325_{tag}_cal_week.png'))
            res['checks'][f'{tag}_week_rows'] = pg.evaluate("""() => ({
              rows: [...document.querySelectorAll('.cal-ev')].map(r=>r.querySelector('.what b').textContent),
              pubs: [...new Set([...document.querySelectorAll('.cal-ev .acts .btn.edge')].map(b=>b.textContent))],
              summary: document.querySelector('#calSummary').textContent })""")

            # 월간
            pg.evaluate("""() => {document.querySelectorAll('#calRange button').forEach(b=>{if(b.dataset.range==='month')b.click();});}""")
            time.sleep(0.6)
            res['checks'][f'{tag}_month_label'] = pg.inner_text('#calAutofill')
            pg.evaluate("document.querySelector('#calAutofill').click()")
            time.sleep(1.0)
            res['checks'][f'{tag}_month_rows'] = pg.evaluate("""() => ({
              count: document.querySelectorAll('.cal-ev').length,
              rows: [...document.querySelectorAll('.cal-ev')].map(r=>r.querySelector('.what b').textContent),
              summary: document.querySelector('#calSummary').textContent,
              pubs: [...new Set([...document.querySelectorAll('.cal-ev .acts .btn.edge')].map(b=>b.textContent))] })""")
            if shots:
                pg.screenshot(path=str(OUT / f'v325_{tag}_cal_month.png'))
            # 다시 주간으로
            pg.evaluate("""() => {document.querySelectorAll('#calRange button').forEach(b=>{if(b.dataset.range==='week')b.click();});}""")
            time.sleep(0.4)

            # P2-10 SNS 연결 1줄 안내
            pg.evaluate("document.querySelector('#tabbar button[data-go=\"setup\"]').click()")
            time.sleep(0.5)
            pg.evaluate("document.querySelector('#snsPanel').scrollIntoView({block:'center'})")
            time.sleep(0.4)
            res['checks'][f'{tag}_sns'] = pg.evaluate("""() => ({
              hints: [...document.querySelectorAll('.oauth-hint')].map(h=>h.textContent),
              disabled: [...document.querySelectorAll('#oauthList .btn')].map(b=>b.disabled),
              gap: (()=>{const h=document.querySelector('.oauth-hint'), b=document.querySelector('#oauthList .btn');
                if(!h||!b) return null; return Math.round(h.getBoundingClientRect().top - b.getBoundingClientRect().bottom);})() })""")
            if shots:
                pg.screenshot(path=str(OUT / f'v325_{tag}_sns.png'))

            # AI 키 1분 안내 (회귀)
            res['checks'][f'{tag}_ai_guide'] = pg.evaluate("""() => {const d=document.querySelector('#aiGuide');
              const b0 = d.open; d.querySelector('summary').click();
              const after = d.open; d.querySelector('summary').click();
              return {openBefore: b0, openAfterClick: after, chip: document.querySelector('#aiGuideChip').textContent,
                      has3: d.querySelectorAll('.ag-steps li').length};}""")

            # P2-8 비서 예시 질문
            pg.evaluate("document.querySelector('#tabbar button[data-go=\"assistant\"]').click()")
            time.sleep(0.6)
            res['checks'][f'{tag}_chat_suggest'] = pg.evaluate("""() => ({
              cards: [...document.querySelectorAll('.cs-item')].map(c=>c.querySelector('b').textContent.replace(/\\s+/g,' ')+' | '+c.querySelector('span').textContent),
              quickFade: document.querySelector('#quickChips').className,
              quickMask: (getComputedStyle(document.querySelector('#quickChips')).maskImage||'').slice(0,20) })""")
            if shots:
                pg.screenshot(path=str(OUT / f'v325_{tag}_assistant.png'))
            pg.evaluate("document.querySelector('.cs-item').click()")
            time.sleep(2.6)
            res['checks'][f'{tag}_chat_after'] = pg.evaluate("""() => ({
              suggestLeft: document.querySelectorAll('.cs-item').length,
              msgs: document.querySelectorAll('#chatLog .msg').length })""")
            if shots:
                pg.screenshot(path=str(OUT / f'v325_{tag}_chat_sent.png'))

            # 사진 편집기 (회귀)
            pg.evaluate("document.querySelector('#tabbar button[data-go=\"make\"]').click()")
            time.sleep(0.4)
            pg.evaluate("document.querySelectorAll('#sampleRow .sample')[1].click()")
            time.sleep(1.0)
            res['checks'][f'{tag}_sample_loaded'] = pg.evaluate("document.querySelectorAll('#mediaRow .media-thumb').length")
            res['checks'][f'{tag}_editor'] = pg.evaluate("""() => {
              const e = document.querySelector('#mediaRow .media-thumb .edit');
              if (e) e.click();
              const m = document.querySelector('#editorModal');
              return {editBtn: !!e, open: m.classList.contains('on'),
                      tabs: document.querySelectorAll('#edTabs button').length,
                      stickers: document.querySelectorAll('#edStickers .ed-sticker').length};}""")
            time.sleep(0.6)
            if shots:
                pg.screenshot(path=str(OUT / f'v325_{tag}_editor.png'))
            if pg.evaluate("document.querySelector('#editorModal').classList.contains('on')"):
                pg.evaluate("document.querySelector('#edClose').click()")
                time.sleep(0.3)

            # 핵심 키워드 → 결과 본문 반영 (회귀)
            pg.evaluate("""() => {const i=document.querySelector('#keyPhrases'); i.value='주차 2시간 무료'; i.dispatchEvent(new Event('input',{bubbles:true}));}""")
            time.sleep(0.3)
            pg.fill('#memo', '오늘 크루아상 새로 나왔어요')
            time.sleep(0.2)
            pg.evaluate("document.querySelector('#makeBtn').click()")
            time.sleep(3.0)
            res['checks'][f'{tag}_kp_apply'] = pg.evaluate("""() => ({
              emptyHidden: document.querySelector('#kpEmpty').hidden,
              txt: document.querySelector('#kpTxt').textContent.trim(),
              inCopy: document.querySelector('#copyText').textContent.indexOf('주차 2시간 무료') >= 0,
              copyLen: document.querySelector('#copyText').textContent.length})""")

            # 탭별 하단 가림 (스크롤 끝)
            tabs = {}
            for t in ['make', 'result', 'assistant', 'calendar', 'setup']:
                pg.evaluate(f"""() => {{document.querySelector('#tabbar button[data-go="{t}"]').click();}}""")
                time.sleep(0.4)
                pg.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
                time.sleep(0.35)
                tabs[t] = pg.evaluate("""() => {
                  const bar = document.querySelector('#tabbar').getBoundingClientRect();
                  const cy = window.innerHeight; let worst = null;
                  document.querySelectorAll('main h2, main h3, main .panel, main .note, main .cal-ev, main .sec, main button, main p').forEach(el => {
                    const r = el.getBoundingClientRect();
                    if (r.width < 4 || r.height < 2 || r.top < 0 || r.bottom > cy + 2) return;
                    const c = Math.min(r.bottom, cy) - Math.max(r.top, bar.top);
                    if (c > 1 && (!worst || c > worst.covered)) worst = {covered: Math.round(c), text: (el.textContent||'').replace(/\\s+/g,' ').trim().slice(0,40)};
                  });
                  return {atBottom: Math.abs(window.scrollY - (document.documentElement.scrollHeight - window.innerHeight)) < 2,
                          worst, mainPadBottom: getComputedStyle(document.querySelector('main')).paddingBottom};}""")
                if shots:
                    pg.screenshot(path=str(OUT / f'v325_{tag}_{t}_bottom.png'))
            res['checks'][f'{tag}_tabs'] = tabs

            res['checks'][f'{tag}_console_errors'] = errs
            if errs:
                res['errors'] += errs
            b.close()
    finally:
        srv.terminate()


run(390, 'w390')
run(320, 'w320', shots=False)
print(json.dumps(res, ensure_ascii=False, indent=1))

c = res['checks']
fail = list(res['errors'])
for w in ('w390', 'w320'):
    if c.get(f'{w}_keyphrases', {}).get('value') != '':
        fail.append(f'{w}: 핵심 키워드 기본값이 비어 있지 않음')
    if c.get(f'{w}_industry') != '베이커리':
        fail.append(f'{w}: 업종 선택 실패')
    if '시연 발행' not in (c.get(f'{w}_week_rows') or {}).get('pubs', []):
        fail.append(f'{w}: 캘린더 발행 버튼이 시연 발행이 아님')
    if '이번 달 자동 채우기' not in (c.get(f'{w}_month_label') or ''):
        fail.append(f'{w}: 월간 버튼 이름')
    if not (c.get(f'{w}_toast_pos') or {}).get('aboveNav'):
        fail.append(f'{w}: 토스트가 내비 위가 아님')
    if len(c.get(f'{w}_chat_suggest', {}).get('cards', [])) < 4:
        fail.append(f'{w}: 비서 예시 질문 4개 미만')
    if not c.get(f'{w}_sns', {}).get('hints'):
        fail.append(f'{w}: SNS 1줄 안내 없음')
    if not c.get(f'{w}_editor', {}).get('open'):
        fail.append(f'{w}: 사진 편집기 안 열림')
    if not c.get(f'{w}_kp_apply', {}).get('inCopy'):
        fail.append(f'{w}: 핵심 키워드가 원고에 안 들어감')
    for tab, v in (c.get(f'{w}_tabs') or {}).items():
        if v.get('worst'):
            fail.append(f'{w}: {tab} 탭 하단 가림 {v["worst"]}')
print('\nFAILURES:', fail if fail else 'none')
sys.exit(1 if fail else 0)
