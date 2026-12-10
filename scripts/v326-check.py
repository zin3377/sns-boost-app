#!/usr/bin/env python3
"""SNS부스트 v3.2.6 검수 — 메모 입력칸 가림 · 넓은 화면 칩 페이드 · 폰트 로딩 후 재계산.

390×844 / 320×568 (모바일) + 1024×800 / 1280×800 (데스크톱)에서 실측하고,
실패가 있으면 exit 1. 스크린샷은 /workspace/_ui_verify/v326/ 에 남긴다.
사용: LD_LIBRARY_PATH=/workspace/.libs/root/usr/lib/x86_64-linux-gnu python3 scripts/v326-check.py
"""
import subprocess, sys, time, json
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path('/workspace/work/snsboost-app')
PORT = 8851
OUT = Path('/workspace/_ui_verify/v326'); OUT.mkdir(parents=True, exist_ok=True)
res = {"checks": {}, "errors": []}

INIT_FONTS = """
(() => {
  let resolveReady;
  const ready = new Promise(r => { resolveReady = r; });
  Object.defineProperty(document, 'fonts', {
    configurable: true,
    get() { return { ready, addEventListener(){}, removeEventListener(){},
                     load(){ return Promise.resolve([]); }, check(){ return true; },
                     forEach(){}, get size(){ return 0; } }; }
  });
  window.__resolveFonts = () => resolveReady('done');
  // 첫 측정 시점에는 칩 줄을 감춰 두어 '페이드 없음' 상태를 만든다
  const st = document.createElement('style');
  st.id = '__hideChips';
  st.textContent = '#industryChips{display:none !important}';
  const tryAdd = () => { const host = document.head || document.documentElement; if (!host) return false; host.appendChild(st); return true; };
  if (!tryAdd()) { const t = setInterval(() => { if (tryAdd()) clearInterval(t); }, 0); }
})();
"""

GEO = """() => {
  const rect = s => { const e = document.querySelector(s); if (!e) return null; const b = e.getBoundingClientRect();
    return {l: Math.round(b.left), t: Math.round(b.top), r: Math.round(b.right), b: Math.round(b.bottom)}; };
  const nav = rect('#tabbar');
  const hit = a => !!a && !(a.r <= nav.l || a.l >= nav.r || a.b <= nav.t || a.t >= nav.b);
  const memoSec = [...document.querySelectorAll('#screen-make .sec')].find(e => e.textContent.includes('메모'));
  const mb = memoSec.getBoundingClientRect();
  const sec = {l: Math.round(mb.left), t: Math.round(mb.top), r: Math.round(mb.right), b: Math.round(mb.bottom)};
  const memo = rect('#memo');
  const lbl = document.querySelector('#memo').closest('.panel').querySelector('.lbl').getBoundingClientRect();
  return {nav, sec, memo, label: {l: Math.round(lbl.left), t: Math.round(lbl.top), r: Math.round(lbl.right), b: Math.round(lbl.bottom)},
          secHit: hit(sec), labelHit: hit({l: Math.round(lbl.left), t: Math.round(lbl.top), r: Math.round(lbl.right), b: Math.round(lbl.bottom)}),
          memoHit: hit(memo), gapTitle: nav.t - sec.b,
          mainPad: getComputedStyle(document.querySelector('main')).paddingBottom,
          scrollPad: getComputedStyle(document.documentElement).scrollPaddingBottom};
}"""

CHIP = """(sel) => {
  const el = document.querySelector(sel);
  if (!el) return null;
  const cs = getComputedStyle(el);
  return {cls: el.className, sw: el.scrollWidth, cw: el.clientWidth,
          mask: (cs.maskImage || cs.webkitMaskImage || 'none').slice(0, 24),
          fade: el.classList.contains('fade-r')};
}"""

TABS = """() => {
  const out = {};
  const bar = document.querySelector('#tabbar').getBoundingClientRect();
  const cy = window.innerHeight;
  let worst = null;
  document.querySelectorAll('main h2, main h3, main .panel, main .note, main .cal-ev, main .sec, main button, main p, main textarea, main input').forEach(el => {
    const r = el.getBoundingClientRect();
    if (r.width < 4 || r.height < 2 || r.top < 0 || r.bottom > cy + 2) return;
    const c = Math.min(r.bottom, cy) - Math.max(r.top, bar.top);
    if (c > 1 && (!worst || c > worst.covered)) worst = {covered: Math.round(c), text: (el.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 40)};
  });
  out.worst = worst;
  out.atBottom = Math.abs(window.scrollY - (document.documentElement.scrollHeight - window.innerHeight)) < 2;
  return out;
}"""


def with_server(fn):
    srv = subprocess.Popen([sys.executable, '-m', 'http.server', str(PORT)], cwd=str(ROOT),
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.0)
    try:
        return fn()
    finally:
        srv.terminate()


def run(width, height, tag, mobile, shots=True):
    def body():
        with sync_playwright() as p:
            b = p.chromium.launch()
            ctx = b.new_context(viewport={'width': width, 'height': height}, device_scale_factor=2,
                                is_mobile=mobile, has_touch=mobile, locale='ko-KR')
            pg = ctx.new_page()
            errs = []
            pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
            pg.on('pageerror', lambda e: errs.append('pageerror: ' + str(e)))
            pg.goto(f'http://127.0.0.1:{PORT}/index.html', wait_until='networkidle')
            time.sleep(1.0)
            pg.evaluate("document.querySelector('#obSkip') && document.querySelector('#obSkip').click()")
            time.sleep(2.6)  # 시작 토스트가 사라진 뒤 첫 화면 그대로

            # 1) 버전 표기
            res['checks'][f'{tag}_version'] = pg.evaluate("""() => ({
              title: document.title,
              brand: document.querySelector('.brand-name i').textContent,
              about: (document.querySelector('#view-setup').textContent.match(/SNS부스트 v3\\.2\\.\\d/g) || []),
              manifest: document.querySelector('link[rel=manifest]') ? document.querySelector('link[rel=manifest]').href : null})""")

            # 2) 첫 화면 메모 제목·라벨·입력칸 위치
            geo = pg.evaluate(GEO)
            res['checks'][f'{tag}_memo_first'] = geo
            if shots:
                pg.screenshot(path=str(OUT / f'{tag}_first.png'))

            # 3) 메모로 이동했을 때 입력칸 전체가 내비 위로
            pg.evaluate("document.querySelector('#memo').focus(); document.querySelector('#memo').scrollIntoView({block:'nearest'})")
            time.sleep(0.7)
            res['checks'][f'{tag}_memo_focus'] = pg.evaluate("""() => {
              const n = document.querySelector('#tabbar').getBoundingClientRect();
              const m = document.querySelector('#memo').getBoundingClientRect();
              return {memoTop: Math.round(m.top), memoBottom: Math.round(m.bottom), navTop: Math.round(n.top),
                      clear: m.bottom <= n.top + 1};}""")
            if shots:
                pg.screenshot(path=str(OUT / f'{tag}_focus.png'))
            pg.evaluate("window.scrollTo(0, 0)")
            time.sleep(0.4)

            # 4) 업종 칩 페이드 (넓은 화면 포함) + 끝까지 스크롤 시 해제
            f0 = pg.evaluate(CHIP, '#industryChips')
            pg.evaluate("document.querySelector('#industryChips').scrollLeft = 99999")
            time.sleep(0.35)
            f1 = pg.evaluate(CHIP, '#industryChips')
            pg.evaluate("document.querySelector('#industryChips').scrollLeft = 0")
            time.sleep(0.35)
            f2 = pg.evaluate(CHIP, '#industryChips')
            res['checks'][f'{tag}_chip_industry'] = {'start': f0, 'atEnd': f1, 'back': f2}

            # 5) 비서 추천 칩 페이드
            pg.evaluate("document.querySelector('#tabbar button[data-go=\"assistant\"]').click()")
            time.sleep(0.8)
            res['checks'][f'{tag}_chip_assistant'] = pg.evaluate(CHIP, '#quickChips')
            if shots:
                pg.screenshot(path=str(OUT / f'{tag}_assistant.png'))
            pg.evaluate("document.querySelector('#tabbar button[data-go=\"make\"]').click()")
            time.sleep(0.5)

            # 6) 탭 5개 스크롤 끝에서 내비 가림 0
            tabs = {}
            for t in ['make', 'result', 'assistant', 'calendar', 'setup']:
                pg.evaluate(f"""() => {{document.querySelector('#tabbar button[data-go="{t}"]').click();}}""")
                time.sleep(0.45)
                pg.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
                time.sleep(0.4)
                tabs[t] = pg.evaluate(TABS)
                if shots and t in ('make', 'setup'):
                    pg.screenshot(path=str(OUT / f'{tag}_bottom_{t}.png'))
            res['checks'][f'{tag}_tabs_bottom'] = tabs
            pg.evaluate("window.scrollTo(0, 0)")
            pg.evaluate("document.querySelector('#tabbar button[data-go=\"make\"]').click()")
            time.sleep(0.4)

            # 8) 창 크기 변경 시 재계산 (넓혀서 다 들어가게 → 페이드 사라짐, 되돌리면 복귀)
            if not mobile:
                wide = pg.evaluate("""async () => {
                  const el = document.querySelector('#industryChips');
                  el.style.width = '2400px';
                  window.dispatchEvent(new Event('resize'));
                  await new Promise(r => setTimeout(r, 350));
                  const fit = {fade: el.classList.contains('fade-r'), sw: el.scrollWidth, cw: el.clientWidth};
                  el.style.width = '';
                  window.dispatchEvent(new Event('resize'));
                  await new Promise(r => setTimeout(r, 350));
                  return {fitWide: fit, back: {fade: el.classList.contains('fade-r'), sw: el.scrollWidth, cw: el.clientWidth}};
                }""")
                res['checks'][f'{tag}_resize'] = wide

            res['checks'][f'{tag}_console_errors'] = errs
            if errs:
                res['errors'] += [f'{tag}: {e}' for e in errs]
            b.close()
    with_server(body)


run(390, 844, 'w390', True)
run(320, 568, 'w320', True)
run(1024, 800, 'w1024', False)
run(1280, 800, 'w1280', False)


def run_fonts_probe():
    """웹폰트가 늦게 준비되는 상황을 흉내 내, fonts.ready 뒤에 페이드가 다시 계산되는지 본다."""
    def body():
        with sync_playwright() as p:
            b = p.chromium.launch()
            ctx = b.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2,
                                is_mobile=True, has_touch=True, locale='ko-KR')
            pg = ctx.new_page()
            errs = []
            pg.on('pageerror', lambda e: errs.append('pageerror: ' + str(e)))
            pg.add_init_script(INIT_FONTS)
            pg.goto(f'http://127.0.0.1:{PORT}/index.html', wait_until='networkidle')
            time.sleep(1.0)
            pg.evaluate("document.querySelector('#obSkip') && document.querySelector('#obSkip').click()")
            time.sleep(1.0)
            res['checks']['w390_fonts_hook'] = pg.evaluate("""async () => {
              const el = document.querySelector('#industryChips');
              const whenHidden = el.classList.contains('fade-r');    // 칩 줄이 감춰진 채 첫 측정됨
              const st = document.getElementById('__hideChips');
              if (st) st.remove();                                    // 다시 보이지만 아직 재계산 전
              await new Promise(r => requestAnimationFrame(r));
              const beforeResolve = el.classList.contains('fade-r');
              window.__resolveFonts();                                // 웹폰트 로딩 완료 시점(fonts.ready)
              await new Promise(r => setTimeout(r, 400));
              return {whenHidden, beforeResolve, afterFonts: el.classList.contains('fade-r'),
                      sw: el.scrollWidth, cw: el.clientWidth,
                      mask: (getComputedStyle(el).maskImage || 'none').slice(0, 24)};
            }""")
            res['checks']['w390_fonts_hook_errors'] = errs
            if errs:
                res['errors'] += errs
            b.close()
    with_server(body)


run_fonts_probe()

print(json.dumps(res, ensure_ascii=False, indent=1))

c = res['checks']
fail = list(res['errors'])
for w in ('w390', 'w320', 'w1024', 'w1280'):
    v = c.get(f'{w}_version') or {}
    if 'v3.2.6' not in v.get('title', ''):
        fail.append(f'{w}: <title> 버전')
    if v.get('brand') != 'v3.2.6':
        fail.append(f'{w}: 헤더 배지 버전 {v.get("brand")}')
    if not any('v3.2.6' in x for x in v.get('about', [])):
        fail.append(f'{w}: 설정 "이 앱에 대해" 버전')
    m = c.get(f'{w}_memo_first') or {}
    if m.get('secHit'):
        fail.append(f'{w}: 첫 화면 메모 제목이 내비에 가림 {m.get("sec")}')
    # 라벨·입력칸은 첫 화면에서 '보이는 만큼' 보이고, 포커스·스크롤 끝에서는 완전히 비켜야 한다(아래 검사).
    if (c.get(f'{w}_memo_focus') or {}).get('clear') is not True:
        fail.append(f'{w}: 메모 포커스 후에도 입력칸이 내비에 걸림 {c.get(f"{w}_memo_focus")}')
    ch = (c.get(f'{w}_chip_industry') or {})
    if not (ch.get('start') or {}).get('fade'):
        fail.append(f'{w}: 업종 칩 페이드 없음 {ch.get("start")}')
    if 'gradient' not in ((ch.get('start') or {}).get('mask') or ''):
        fail.append(f'{w}: 업종 칩 mask가 그라데이션이 아님 {ch.get("start")}')
    if (ch.get('atEnd') or {}).get('fade'):
        fail.append(f'{w}: 끝까지 스크롤해도 업종 칩 페이드가 남음')
    if not (ch.get('back') or {}).get('fade'):
        fail.append(f'{w}: 되돌아오면 업종 칩 페이드 복귀 실패')
    q = c.get(f'{w}_chip_assistant') or {}
    q_over = (q.get('sw') or 0) - (q.get('cw') or 0) > 4
    if q_over and not q.get('fade'):
        fail.append(f'{w}: 비서 추천 칩이 넘치는데 페이드 없음 {q}')
    if not q_over and q.get('fade'):
        fail.append(f'{w}: 비서 추천 칩이 다 보이는데 페이드가 남음 {q}')
    for tab, v in (c.get(f'{w}_tabs_bottom') or {}).items():
        if v.get('worst'):
            fail.append(f'{w}: {tab} 탭 스크롤 끝 가림 {v["worst"]}')
fh = c.get('w390_fonts_hook') or {}
if fh.get('whenHidden') is not False:
    fail.append(f'폰트 훅 전제(숨김 상태 페이드 없음) 실패 {fh}')
if fh.get('beforeResolve') is not False:
    fail.append(f'폰트 훅 전제(다시 보여도 재계산 전) 실패 {fh}')
if fh.get('afterFonts') is not True:
    fail.append(f'폰트 로딩 후 페이드 재계산 실패 {fh}')
for w in ('w1024', 'w1280'):
    rz = c.get(f'{w}_resize') or {}
    if (rz.get('fitWide') or {}).get('fade'):
        fail.append(f'{w}: 칩이 다 들어가는데도 페이드가 남음 {rz.get("fitWide")}')
    if not (rz.get('back') or {}).get('fade'):
        fail.append(f'{w}: 창 크기 복귀 후 페이드 재계산 실패')

print('\nFAILURES:', fail if fail else 'none')
sys.exit(1 if fail else 0)
