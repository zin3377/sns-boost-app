/**
 * SNS부스트 자동발행 서버 — 단위 테스트
 *
 * 실행: npm test   (= node --test test/worker.test.mjs)
 * Node 20+ 에서 동작합니다. Meta API는 모두 mock fetch로 대체하며 실제 네트워크를 쓰지 않습니다.
 */
import test from 'node:test';
import assert from 'node:assert/strict';

import {
  fetch as workerFetch,
  scheduled as workerScheduled,
  safeReturnUrl,
  clampText,
  normalizeTargets,
  publicAccounts,
  __setSleepForTests,
} from '../src/worker.js';

const APP_ORIGIN = 'https://zin3377.github.io';

/* ---------------------------------------------------------------- 도우미 */

class MemoryKV {
  constructor() {
    this.map = new Map();
  }
  async get(key) {
    const row = this.map.get(key);
    if (!row) return null;
    if (row.expires && row.expires < Date.now()) { this.map.delete(key); return null; }
    return row.value;
  }
  async put(key, value, options = {}) {
    const expires = options.expirationTtl ? Date.now() + options.expirationTtl * 1000 : 0;
    this.map.set(key, { value: String(value), expires });
  }
  async delete(key) { this.map.delete(key); }
  async list({ prefix = '', cursor = undefined, limit = 1000 } = {}) {
    const names = [...this.map.keys()].filter((k) => k.startsWith(prefix)).sort();
    const start = cursor ? names.indexOf(cursor) + 1 : 0;
    const slice = names.slice(start, start + limit);
    const complete = start + slice.length >= names.length;
    return {
      keys: slice.map((name) => ({ name })),
      list_complete: complete,
      cursor: complete ? undefined : slice[slice.length - 1],
    };
  }
}

function makeEnv(overrides = {}) {
  return {
    SB: new MemoryKV(),
    APP_ORIGIN,
    PUBLIC_BASE_URL: 'https://api.snsboost.test',
    THREADS_APP_ID: '111222333',
    THREADS_APP_SECRET: 'threads-secret',
    IG_APP_ID: '444555666',
    IG_APP_SECRET: 'ig-secret',
    ...overrides,
  };
}

function jsonResponse(data, status = 200) {
  return new Response(JSON.stringify(data), { status, headers: { 'content-type': 'application/json' } });
}

/** Meta API mock — 경로 조각으로 응답을 고른다 */
function mockMeta(routes) {
  const calls = [];
  globalThis.fetch = async (input, init = {}) => {
    const url = String(input);
    const call = { url, method: (init.method || 'GET').toUpperCase(), body: init.body || null };
    calls.push(call);
    for (const [needle, handler] of routes) {
      if (url.includes(needle)) {
        const out = typeof handler === 'function' ? handler(call) : handler;
        if (out instanceof Response) return out;
        return jsonResponse(out);
      }
    }
    return jsonResponse({ error: { message: `unexpected ${url}`, code: 1 } }, 404);
  };
  return calls;
}

function parseBody(call) {
  return new URLSearchParams(String(call.body || ''));
}

async function request(env, path, { method = 'GET', body, headers = {} } = {}) {
  const init = { method, headers: { ...headers } };
  if (body !== undefined) {
    init.body = typeof body === 'string' ? body : JSON.stringify(body);
    if (!init.headers['content-type']) init.headers['content-type'] = 'application/json';
  }
  return workerFetch(new Request(`https://api.snsboost.test${path}`, init), env);
}

/**
 * Origin 헤더는 브라우저가 스크립트에서 설정하지 못하게 막는(forbidden) 헤더라
 * Chromium에서 도는 이 테스트 러너에서는 Request에 실리지 않습니다.
 * 워커가 쓰는 부분(headers.get · method · url · text)만 흉내 낸 요청을 넘겨 CORS를 검사합니다.
 */
function requestWithOrigin(env, path, origin, { method = 'GET' } = {}) {
  const base = new Request(`https://api.snsboost.test${path}`, { method });
  return workerFetch({
    url: base.url,
    method: base.method,
    headers: { get: (name) => (String(name).toLowerCase() === 'origin' ? origin : base.headers.get(name)) },
    text: () => base.text(),
  }, env);
}

async function readJson(response) {
  return JSON.parse(await response.text());
}

async function connectThreads(env) {
  const start = await request(env, `/auth/threads/start?return=${encodeURIComponent(APP_ORIGIN + '/sns-boost-app/')}`);
  assert.equal(start.status, 302);
  const state = new URL(start.headers.get('location')).searchParams.get('state');
  mockMeta([
    ['/oauth/access_token', { access_token: 'short-threads', token_type: 'bearer', user_id: 17841400000000001 }],
    ['/access_token', { access_token: 'long-threads', expires_in: 5183944 }],
    ['/v1.0/me', { id: '17841400000000001', username: 'my_shop_threads' }],
  ]);
  const cb = await request(env, `/auth/threads/callback?code=CODE1&state=${state}`);
  assert.equal(cb.status, 302);
  const hash = new URLSearchParams(cb.headers.get('location').split('#')[1]);
  return hash.get('sb_link');
}

async function connectInstagram(env) {
  const start = await request(env, `/auth/instagram/start?return=${encodeURIComponent(APP_ORIGIN + '/sns-boost-app/')}`);
  const state = new URL(start.headers.get('location')).searchParams.get('state');
  mockMeta([
    ['/oauth/access_token', { access_token: 'short-ig', user_id: '17841400000000002', permissions: 'instagram_business_basic' }],
    ['/access_token', { access_token: 'long-ig', expires_in: 5184000 }],
    ['/v23.0/me', { user_id: '17841400000000002', username: 'my_shop_ig' }],
  ]);
  const cb = await request(env, `/auth/instagram/callback?code=CODE2&state=${state}`);
  const hash = new URLSearchParams(cb.headers.get('location').split('#')[1]);
  return hash.get('sb_link');
}

test.before(() => {
  __setSleepForTests(async () => {});
});

test.after(() => {
  __setSleepForTests(null);
});

/* ---------------------------------------------------------------- 기본 */

test('health: 서버 상태와 설정된 프로바이더를 돌려준다', async () => {
  const env = makeEnv();
  const res = await request(env, '/health');
  assert.equal(res.status, 200);
  const body = await readJson(res);
  assert.equal(body.ok, true);
  assert.equal(body.service, 'snsboost-api');
  assert.deepEqual(body.providers, { threads: true, instagram: true });
  assert.equal(body.ready, true);
});

test('health: Meta 키가 없으면 ready=false', async () => {
  const env = makeEnv({ THREADS_APP_ID: '', THREADS_APP_SECRET: '', IG_APP_ID: '', IG_APP_SECRET: '' });
  const body = await readJson(await request(env, '/health'));
  assert.deepEqual(body.providers, { threads: false, instagram: false });
  assert.equal(body.ready, false);
});

test('CORS: 허용된 앱 주소에는 ACAO를 주고 다른 주소에는 주지 않는다', async () => {
  const env = makeEnv();
  const preflight = await requestWithOrigin(env, '/api/publish', APP_ORIGIN, { method: 'OPTIONS' });
  assert.equal(preflight.status, 204);
  assert.equal(preflight.headers.get('access-control-allow-origin'), APP_ORIGIN);
  assert.match(preflight.headers.get('access-control-allow-methods'), /POST/);

  const evil = await requestWithOrigin(env, '/health', 'https://evil.example');
  assert.equal(evil.headers.get('access-control-allow-origin'), null);
});

test('CORS: localhost 개발 서버도 허용', async () => {
  const env = makeEnv();
  const res = await requestWithOrigin(env, '/health', 'http://localhost:5173');
  assert.equal(res.headers.get('access-control-allow-origin'), 'http://localhost:5173');
});

/* ---------------------------------------------------------------- OAuth */

test('auth/threads/start: Threads 인증 주소로 302 (scope·state·redirect_uri)', async () => {
  const env = makeEnv();
  const res = await request(env, `/auth/threads/start?return=${encodeURIComponent(APP_ORIGIN + '/sns-boost-app/')}`);
  assert.equal(res.status, 302);
  const location = new URL(res.headers.get('location'));
  assert.equal(location.origin + location.pathname, 'https://threads.com/oauth/authorize');
  assert.equal(location.searchParams.get('client_id'), '111222333');
  assert.equal(location.searchParams.get('scope'), 'threads_basic,threads_content_publish');
  assert.equal(location.searchParams.get('response_type'), 'code');
  assert.equal(location.searchParams.get('redirect_uri'), 'https://api.snsboost.test/auth/threads/callback');
  assert.ok(location.searchParams.get('state'));
  const stored = await env.SB.get(`state:${location.searchParams.get('state')}`);
  assert.ok(stored);
});

test('auth/instagram/start: Instagram 로그인 주소로 302 (instagram_business 스코프)', async () => {
  const env = makeEnv();
  const res = await request(env, '/auth/instagram/start');
  const location = new URL(res.headers.get('location'));
  assert.equal(location.origin + location.pathname, 'https://www.instagram.com/oauth/authorize');
  assert.equal(location.searchParams.get('client_id'), '444555666');
  assert.equal(location.searchParams.get('scope'), 'instagram_business_basic,instagram_business_content_publish');
  assert.equal(location.searchParams.get('enable_fb_login'), 'false');
});

test('auth/threads/callback: 단기→장기 토큰 교환 후 세션 토큰을 앱으로 돌려준다', async () => {
  const env = makeEnv();
  const start = await request(env, `/auth/threads/start?return=${encodeURIComponent(APP_ORIGIN + '/sns-boost-app/')}`);
  const state = new URL(start.headers.get('location')).searchParams.get('state');
  const calls = mockMeta([
    ['/oauth/access_token', { access_token: 'short-threads', user_id: 17841400000000001 }],
    ['/access_token', { access_token: 'long-threads', expires_in: 5183944 }],
    ['/v1.0/me', { id: '17841400000000001', username: 'my_shop_threads' }],
  ]);

  const res = await request(env, `/auth/threads/callback?code=ABC&state=${state}#_`);
  assert.equal(res.status, 302);
  const target = res.headers.get('location');
  assert.ok(target.startsWith(APP_ORIGIN + '/sns-boost-app/#'));
  const hash = new URLSearchParams(target.split('#')[1]);
  assert.match(hash.get('sb_link'), /^sb_[0-9a-f]{48}$/);
  assert.equal(hash.get('sb_provider'), 'threads');
  assert.equal(hash.get('sb_user'), 'my_shop_threads');

  // 교환 요청에 앱 시크릿과 코드가 실렸는지
  const exchange = calls.find((c) => c.url.includes('/oauth/access_token'));
  const form = parseBody(exchange);
  assert.equal(form.get('client_secret'), 'threads-secret');
  assert.equal(form.get('code'), 'ABC');
  assert.equal(form.get('grant_type'), 'authorization_code');
  assert.equal(form.get('redirect_uri'), 'https://api.snsboost.test/auth/threads/callback');

  // state는 한 번 쓰면 지워진다
  assert.equal(await env.SB.get(`state:${state}`), null);
});

test('auth callback: 사용자가 취소하면 sb_error와 함께 앱으로 돌아간다', async () => {
  const env = makeEnv();
  const start = await request(env, `/auth/threads/start?return=${encodeURIComponent(APP_ORIGIN + '/sns-boost-app/')}`);
  const state = new URL(start.headers.get('location')).searchParams.get('state');
  globalThis.fetch = async () => jsonResponse({});
  const res = await request(env, `/auth/threads/callback?error=access_denied&error_description=The+user+denied&state=${state}`);
  const hash = new URLSearchParams(res.headers.get('location').split('#')[1]);
  assert.equal(hash.get('sb_error'), '연결을 취소하셨어요');
});

test('auth callback: 외부 도메인으로는 돌려보내지 않는다(오픈 리다이렉트 방지)', async () => {
  const env = makeEnv();
  const res = await request(env, `/auth/threads/start?return=${encodeURIComponent('https://evil.example/steal')}`);
  const state = new URL(res.headers.get('location')).searchParams.get('state');
  mockMeta([['/oauth/access_token', { access_token: 'x', user_id: 1 }], ['/v1.0/me', { id: '1', username: 'u' }]]);
  const cb = await request(env, `/auth/threads/callback?code=C&state=${state}`);
  assert.ok(cb.headers.get('location').startsWith(APP_ORIGIN));
  assert.equal(safeReturnUrl(env, 'https://evil.example/x'), defaultReturnOf(env));
});

function defaultReturnOf(env) {
  return env.APP_ORIGIN + '/';
}

test('api/session: 연결된 계정의 아이디·만료일을 보여준다', async () => {
  const env = makeEnv();
  const token = await connectThreads(env);
  const res = await request(env, '/api/session', { headers: { authorization: `Bearer ${token}` } });
  const body = await readJson(res);
  assert.equal(body.ok, true);
  assert.equal(body.accounts.threads.connected, true);
  assert.equal(body.accounts.threads.username, 'my_shop_threads');
  assert.equal(body.accounts.instagram.connected, false);
  assert.ok(body.accounts.threads.expires_at > Date.now());
});

test('api/unlink: 연결 해제 후 세션에서 계정이 빠진다', async () => {
  const env = makeEnv();
  const token = await connectThreads(env);
  const res = await request(env, '/api/unlink', { method: 'POST', headers: { authorization: `Bearer ${token}` }, body: { provider: 'threads' } });
  const body = await readJson(res);
  assert.equal(body.accounts.threads.connected, false);
});

/* ---------------------------------------------------------------- 미디어 */

const PNG_B64 = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==';

test('api/media: base64 PNG를 저장하고 공개 URL을 돌려준다', async () => {
  const env = makeEnv();
  const res = await request(env, '/api/media', { method: 'POST', body: { data: `data:image/png;base64,${PNG_B64}` } });
  const body = await readJson(res);
  assert.equal(body.ok, true);
  assert.match(body.url, /^https:\/\/api\.snsboost\.test\/media\/[0-9a-f]{32}\.png$/);
  assert.equal(body.mime, 'image/png');

  const media = await request(env, new URL(body.url).pathname);
  assert.equal(media.status, 200);
  assert.equal(media.headers.get('content-type'), 'image/png');
  assert.equal(media.headers.get('access-control-allow-origin'), '*');
  const bytes = new Uint8Array(await media.arrayBuffer());
  assert.equal(bytes[0], 0x89);
  assert.equal(bytes[1], 0x50);
});

test('api/media: data URL 접두사 없이도 되고, 빈 값은 400', async () => {
  const env = makeEnv();
  const good = await readJson(await request(env, '/api/media', { method: 'POST', body: { data: PNG_B64 } }));
  assert.equal(good.ok, true);
  const bad = await request(env, '/api/media', { method: 'POST', body: { data: '' } });
  assert.equal(bad.status, 400);
  const notBase64 = await request(env, '/api/media', { method: 'POST', body: { data: '!!!not-base64!!!' } });
  assert.equal(notBase64.status, 400);
});

test('media: 없는 id는 404', async () => {
  const env = makeEnv();
  const res = await request(env, '/media/0123456789abcdef0123456789abcdef.png');
  assert.equal(res.status, 404);
});

/* ---------------------------------------------------------------- 발행 */

test('api/publish: 연결된 계정이 없으면 not_connected로 안내한다', async () => {
  const env = makeEnv();
  const res = await request(env, '/api/publish', { method: 'POST', body: { text: '안녕하세요', targets: ['threads'] } });
  assert.equal(res.status, 400);
  const body = await readJson(res);
  assert.equal(body.error, 'not_connected');
  assert.match(body.message, /SNS 자동연동/);
});

test('api/publish: Threads 이미지 게시 — container → threads_publish 순서와 파라미터', async () => {
  const env = makeEnv();
  const token = await connectThreads(env);
  const calls = mockMeta([
    ['/threads_publish', { id: '17900000000000001' }],
    ['/threads', (call) => (call.url.includes('/threads?') || call.url.endsWith('/threads')) ? { id: 'container-1' } : { id: 'x' }],
    ['/container-1', { status: 'FINISHED' }],
  ]);

  const res = await request(env, '/api/publish', {
    method: 'POST',
    body: {
      session: token,
      targets: ['threads'],
      text: '오늘 딸기라떼 1+1',
      image_url: 'https://api.snsboost.test/media/aaa.png',
    },
  });
  const body = await readJson(res);
  assert.equal(body.ok, true);
  assert.equal(body.results[0].channel, 'threads');
  assert.equal(body.results[0].id, '17900000000000001');

  const create = calls.find((c) => c.url.endsWith('/17841400000000001/threads'));
  const createForm = parseBody(create);
  assert.equal(createForm.get('media_type'), 'IMAGE');
  assert.equal(createForm.get('image_url'), 'https://api.snsboost.test/media/aaa.png');
  assert.equal(createForm.get('text'), '오늘 딸기라떼 1+1');
  assert.equal(createForm.get('access_token'), 'long-threads');

  const publish = calls.find((c) => c.url.includes('/threads_publish'));
  assert.equal(parseBody(publish).get('creation_id'), 'container-1');
});

test('api/publish: 이미지가 없으면 Threads는 TEXT 게시', async () => {
  const env = makeEnv();
  const token = await connectThreads(env);
  const calls = mockMeta([
    ['/threads_publish', { id: '17900000000000002' }],
    ['/threads', { id: 'container-2' }],
    ['/container-2', { status: 'FINISHED' }],
  ]);
  await request(env, '/api/publish', { method: 'POST', body: { session: token, targets: ['threads'], text: '글만' } });
  const form = parseBody(calls.find((c) => c.url.endsWith('/threads')));
  assert.equal(form.get('media_type'), 'TEXT');
  assert.equal(form.get('image_url'), null);
});

test('api/publish: Instagram은 이미지 필수, container → media_publish', async () => {
  const env = makeEnv();
  const token = await connectInstagram(env);
  const calls = mockMeta([
    ['/media_publish', { id: 'ig-post-1' }],
    ['/17841400000000002/media', { id: 'ig-container-1' }],
    ['/ig-container-1', { status_code: 'FINISHED' }],
  ]);

  const noImage = await request(env, '/api/publish', { method: 'POST', body: { session: token, targets: ['instagram'], text: '사진 없음' } });
  assert.equal(noImage.status, 502);
  const noImageBody = await readJson(noImage);
  assert.equal(noImageBody.results[0].error, 'image_required');

  const res = await request(env, '/api/publish', {
    method: 'POST',
    body: { session: token, targets: ['instagram'], text: '카드 발행', image_url: 'https://api.snsboost.test/media/bbb.png' },
  });
  const body = await readJson(res);
  assert.equal(body.ok, true);
  assert.equal(body.results[0].channel, 'instagram');

  const create = calls.find((c) => c.url.endsWith('/v23.0/17841400000000002/media'));
  assert.equal(parseBody(create).get('image_url'), 'https://api.snsboost.test/media/bbb.png');
  const publish = calls.find((c) => c.url.includes('/media_publish'));
  assert.equal(parseBody(publish).get('creation_id'), 'ig-container-1');
});

test('api/publish: 두 채널 동시 — 한쪽만 실패해도 나머지는 게시', async () => {
  const env = makeEnv();
  const threadsToken = await connectThreads(env);
  const igToken = await connectInstagram(env);
  // 두 세션을 합친다: 같은 요청에 두 토큰을 쓰는 상황을 만들기 위해 세션을 합쳐 둔다
  const merged = await request(env, '/api/accounts', { method: 'POST', body: { session: threadsToken } });
  assert.equal(merged.status, 200);

  const token = await (async () => {
    // 하나의 세션에 두 계정을 넣는다 (실제로는 두 번 로그인)
    const sessionRaw = await env.SB.get(`sess:${await hashToken(threadsToken)}`);
    const record = JSON.parse(sessionRaw);
    record.accounts.instagram = {
      access_token: 'long-ig', user_id: '17841400000000002', username: 'my_shop_ig', expires_at: Date.now() + 86400000,
    };
    await env.SB.put(`sess:${await hashToken(threadsToken)}`, JSON.stringify(record));
    return threadsToken;
  })();
  assert.ok(igToken);

  mockMeta([
    ['/threads_publish', { id: 't-1' }],
    ['/17841400000000001/threads', { id: 'c-t' }],
    ['/c-t', { status: 'FINISHED' }],
    ['/media_publish', new Response(JSON.stringify({ error: { message: 'Media is not ready', code: 9007 } }), { status: 400, headers: { 'content-type': 'application/json' } })],
    ['/17841400000000002/media', { id: 'c-ig' }],
    ['/c-ig', { status_code: 'FINISHED' }],
  ]);

  const res = await request(env, '/api/publish', {
    method: 'POST',
    body: { session: token, targets: ['threads', 'instagram'], text: '둘 다', image_url: 'https://api.snsboost.test/media/c.png' },
  });
  const body = await readJson(res);
  assert.equal(body.ok, true);
  assert.equal(body.results[0].ok, true);
  assert.equal(body.results[1].ok, false);
  assert.equal(body.results[1].channel, 'instagram');
});

async function hashToken(token) {
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(token));
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, '0')).join('');
}

test('api/publish: 세션 없이 직접 토큰(테스트/개인용)으로도 발행', async () => {
  const env = makeEnv();
  const calls = mockMeta([
    ['/threads_publish', { id: 'direct-1' }],
    ['/17841400000000009/threads', { id: 'c-direct' }],
    ['/c-direct', { status: 'FINISHED' }],
  ]);
  const res = await request(env, '/api/publish', {
    method: 'POST',
    body: {
      targets: ['threads'],
      text: '직접 토큰 발행',
      tokens: { threads: { access_token: 'manual-token', user_id: '17841400000000009' } },
    },
  });
  const body = await readJson(res);
  assert.equal(body.ok, true);
  assert.equal(parseBody(calls.find((c) => c.url.endsWith('/threads'))).get('access_token'), 'manual-token');
});

test('api/publish: Threads 500자 제한으로 자른다', async () => {
  const env = makeEnv();
  const token = await connectThreads(env);
  const calls = mockMeta([
    ['/threads_publish', { id: 'x' }],
    ['/17841400000000001/threads', { id: 'c-long' }],
    ['/c-long', { status: 'FINISHED' }],
  ]);
  await request(env, '/api/publish', { method: 'POST', body: { session: token, targets: ['threads'], text: '가'.repeat(700) } });
  const form = parseBody(calls.find((c) => c.url.endsWith('/threads')));
  assert.equal(form.get('text').length, 500);
  assert.equal(clampText('짧은 글', 500), '짧은 글');
});

test('api/publish: Meta 오류는 한국어 안내로 바꾼다', async () => {
  const env = makeEnv();
  const token = await connectThreads(env);
  mockMeta([
    ['/17841400000000001/threads', new Response(JSON.stringify({ error: { message: 'Error validating access token', code: 190 } }), { status: 400, headers: { 'content-type': 'application/json' } })],
  ]);
  const res = await request(env, '/api/publish', { method: 'POST', body: { session: token, targets: ['threads'], text: 'x' } });
  const body = await readJson(res);
  assert.equal(body.results[0].ok, false);
  assert.match(body.results[0].message, /다시 연결/);
});

/* ---------------------------------------------------------------- 예약 */

test('api/schedule: 등록 → 목록 → 삭제', async () => {
  const env = makeEnv();
  const token = await connectThreads(env);
  const when = Date.now() + 3600000;
  const created = await readJson(await request(env, '/api/schedule', {
    method: 'POST',
    body: { session: token, targets: ['threads'], text: '내일 아침 발행', image_url: 'https://api.snsboost.test/media/d.png', when: new Date(when).toISOString() },
  }));
  assert.equal(created.ok, true);
  assert.match(created.id, /^[0-9a-f]{16}$/);
  assert.equal(created.when, when);
  assert.ok(created.manage_key);

  const list = await readJson(await request(env, '/api/schedule', { headers: { authorization: `Bearer ${token}` } }));
  assert.equal(list.items.length, 1);
  assert.equal(list.items[0].id, created.id);
  assert.equal(list.items[0].status, 'pending');

  const del = await request(env, `/api/schedule/${created.id}`, { method: 'DELETE', headers: { authorization: `Bearer ${token}` } });
  assert.equal(del.status, 200);
  const after = await readJson(await request(env, '/api/schedule', { headers: { authorization: `Bearer ${token}` } }));
  assert.equal(after.items.length, 0);
});

test('api/schedule: 지난 시각·잘못된 when은 400', async () => {
  const env = makeEnv();
  const token = await connectThreads(env);
  const past = await request(env, '/api/schedule', { method: 'POST', body: { session: token, targets: ['threads'], text: 'x', when: Date.now() - 3600000 } });
  assert.equal(past.status, 400);
  const bad = await request(env, '/api/schedule', { method: 'POST', body: { session: token, targets: ['threads'], text: 'x', when: 'tomorrow' } });
  assert.equal(bad.status, 400);
});

test('api/schedule: 다른 세션/키로는 삭제할 수 없다', async () => {
  const env = makeEnv();
  const token = await connectThreads(env);
  const created = await readJson(await request(env, '/api/schedule', {
    method: 'POST', body: { session: token, targets: ['threads'], text: 'x', when: Date.now() + 60000 },
  }));
  const denied = await request(env, `/api/schedule/${created.id}`, { method: 'DELETE' });
  assert.equal(denied.status, 403);
  const byKey = await request(env, `/api/schedule/${created.id}?key=${created.manage_key}`, { method: 'DELETE' });
  assert.equal(byKey.status, 200);
});

test('cron: 시각이 된 예약을 서버가 대신 발행하고 done 처리', async () => {
  const env = makeEnv();
  const token = await connectThreads(env);
  const when = Date.now() + 120000;
  const created = await readJson(await request(env, '/api/schedule', {
    method: 'POST',
    body: { session: token, targets: ['threads'], text: '예약 발행', when },
  }));

  const calls = mockMeta([
    ['/threads_publish', { id: 'sched-1' }],
    ['/17841400000000001/threads', { id: 'c-sched' }],
    ['/c-sched', { status: 'FINISHED' }],
  ]);

  const early = await workerScheduled({ scheduledTime: Date.now() }, env);
  assert.equal(early.published, 0);
  assert.equal(calls.length, 0);

  const summary = await workerScheduled({ scheduledTime: when + 60000 }, env);
  assert.equal(summary.published, 1);
  const record = JSON.parse(await env.SB.get(`sched:${created.id}`));
  assert.equal(record.status, 'done');
  assert.equal(record.results[0].ok, true);
});

test('cron: 6시간 넘게 지난 예약은 missed 처리', async () => {
  const env = makeEnv();
  const token = await connectThreads(env);
  const when = Date.now() + 120000;
  const created = await readJson(await request(env, '/api/schedule', {
    method: 'POST', body: { session: token, targets: ['threads'], text: '오래된 예약', when },
  }));
  mockMeta([['/threads', { id: 'x' }]]);
  const summary = await workerScheduled({ scheduledTime: when + 7 * 3600000 }, env);
  assert.equal(summary.published, 0);
  const record = JSON.parse(await env.SB.get(`sched:${created.id}`));
  assert.equal(record.status, 'missed');
});

test('cron: 실패하면 재시도(pending)로 두고 두 번째 실패에 failed', async () => {
  const env = makeEnv();
  const token = await connectThreads(env);
  const when = Date.now() + 60000;
  const created = await readJson(await request(env, '/api/schedule', {
    method: 'POST', body: { session: token, targets: ['threads'], text: '실패 예약', when },
  }));
  mockMeta([
    ['/17841400000000001/threads', new Response(JSON.stringify({ error: { message: 'temporary', code: 2 } }), { status: 500, headers: { 'content-type': 'application/json' } })],
  ]);
  await workerScheduled({ scheduledTime: when + 1000 }, env);
  let record = JSON.parse(await env.SB.get(`sched:${created.id}`));
  assert.equal(record.status, 'pending');
  assert.equal(record.attempts, 1);

  await workerScheduled({ scheduledTime: Date.now() + 3600000 }, env);
  record = JSON.parse(await env.SB.get(`sched:${created.id}`));
  assert.equal(record.status, 'failed');
});

test('cron: 반복 예약은 발행 후 7일 뒤로 다시 걸린다', async () => {
  const env = makeEnv();
  const token = await connectThreads(env);
  const when = Date.now() + 60000;
  const created = await readJson(await request(env, '/api/schedule', {
    method: 'POST', body: { session: token, targets: ['threads'], text: '매주', when, repeat_days: 7 },
  }));
  mockMeta([
    ['/threads_publish', { id: 'r1' }],
    ['/17841400000000001/threads', { id: 'c-r' }],
    ['/c-r', { status: 'FINISHED' }],
  ]);
  await workerScheduled({ scheduledTime: when + 1000 }, env);
  const record = JSON.parse(await env.SB.get(`sched:${created.id}`));
  assert.equal(record.status, 'pending');
  assert.equal(record.when, when + 7 * 86400000);
});

test('cron: 만료 임박 토큰은 자동 갱신한다', async () => {
  const env = makeEnv();
  const token = await connectThreads(env);
  const key = await hashToken(token);
  const record = JSON.parse(await env.SB.get(`sess:${key}`));
  record.accounts.threads.expires_at = Date.now() + 2 * 86400000;
  await env.SB.put(`sess:${key}`, JSON.stringify(record));

  const calls = mockMeta([['/refresh_access_token', { access_token: 'refreshed-threads', expires_in: 5183944 }]]);
  const summary = await workerScheduled({ scheduledTime: Date.now() }, env);
  assert.equal(summary.refreshed, 1);
  assert.equal(calls.length, 1);
  const updated = JSON.parse(await env.SB.get(`sess:${key}`));
  assert.equal(updated.accounts.threads.access_token, 'refreshed-threads');
  assert.ok(updated.accounts.threads.expires_at > Date.now() + 30 * 86400000);
});

/* ---------------------------------------------------------------- 기타 */

test('normalizeTargets: 중복·오타를 걸러낸다', () => {
  assert.deepEqual(normalizeTargets(['threads', 'threads', 'facebook', 'instagram']), ['threads', 'instagram']);
  assert.deepEqual(normalizeTargets('threads, instagram'), ['threads', 'instagram']);
  assert.deepEqual(normalizeTargets([]), []);
});

test('publicAccounts: 토큰은 절대 밖으로 나가지 않는다', () => {
  const out = publicAccounts({ accounts: { threads: { access_token: 'secret-token', username: 'u', user_id: '1', expires_at: Date.now() + 86400000 } } });
  assert.equal(out.threads.connected, true);
  assert.equal(JSON.stringify(out).includes('secret-token'), false);
});

test('없는 주소는 404, 잘못된 JSON은 400', async () => {
  const env = makeEnv();
  assert.equal((await request(env, '/nope')).status, 404);
  const bad = await request(env, '/api/publish', { method: 'POST', body: '{not json' });
  assert.equal(bad.status, 400);
  const wrongType = await request(env, '/api/publish', { method: 'POST', body: 'text=1', headers: { 'content-type': 'text/plain' } });
  assert.equal(wrongType.status, 415);
});

test('KV 바인딩이 없으면 안내 메시지와 함께 500', async () => {
  const env = makeEnv({ SB: undefined });
  const res = await request(env, '/api/media', { method: 'POST', body: { data: PNG_B64 } });
  assert.equal(res.status, 500);
  const body = await readJson(res);
  assert.match(body.message, /KV/);
});
