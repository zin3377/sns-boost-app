/**
 * SNS부스트 자동발행 서버 (Cloudflare Worker)
 * ----------------------------------------------------------------------------
 * 웹앱(https://zin3377.github.io/sns-boost-app/)의 [설정 → SNS 자동연동]에서
 * 사용자가 직접 Threads · Instagram 계정을 연결하고, 카드뉴스를 실제로 발행합니다.
 *
 *  · OAuth 2.0 (Threads / Instagram Business Login) → 단기 토큰 → 60일 장기 토큰
 *  · 카드 이미지 업로드/공개 URL 발급 (Meta가 읽어갈 수 있는 주소)
 *  · 즉시 발행 (Threads: container → threads_publish, Instagram: container → media_publish)
 *  · 예약 발행 + Cron(*\/1분) — 사용자가 앱을 꺼 둬도 서버가 발행
 *
 * 저장소: Workers KV (SESSION/스케줄/미디어) — R2 바인딩(MEDIA)이 있으면 미디어는 R2에.
 * 필요한 바인딩·환경변수는 wrangler.toml / README.md 참고.
 *
 * 이 파일은 외부 패키지 없이 Web 표준 API만 씁니다(fetch · crypto · Response).
 */

const VERSION = '1.0.0';

/* ---------------------------------------------------------------- 상수 */

const THREADS_AUTHORIZE = 'https://threads.com/oauth/authorize';
const THREADS_GRAPH = 'https://graph.threads.com';
const IG_AUTHORIZE = 'https://www.instagram.com/oauth/authorize';
const IG_API = 'https://api.instagram.com';
const IG_GRAPH = 'https://graph.instagram.com';
const IG_VERSION = 'v23.0';

const SCOPES = {
  threads: 'threads_basic,threads_content_publish',
  instagram: 'instagram_business_basic,instagram_business_content_publish',
};

const PROVIDER_LABEL = { threads: 'Threads', instagram: 'Instagram' };
const THREADS_TEXT_LIMIT = 500;      // Threads 텍스트 상한(문자)
const IG_CAPTION_LIMIT = 2200;       // Instagram 캡션 상한(문자)
const MAX_MEDIA_BYTES = 8 * 1024 * 1024;
const DEFAULT_APP_ORIGIN = 'https://zin3377.github.io';

const SESSION_TTL = 60 * 60 * 24 * 180;   // 세션 180일
const STATE_TTL = 60 * 10;                // OAuth state 10분
const MAX_POSTS_PER_CRON = 4;             // 무료 플랜 subrequest 보호
const MAX_REFRESH_PER_CRON = 10;
const LATE_GRACE_MS = 6 * 60 * 60 * 1000; // 6시간 이상 지난 예약은 건너뜀

/* ---------------------------------------------------------------- 공통 */

function json(data, status = 200, headers = {}) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store', ...headers },
  });
}

function ok(data = {}) { return json({ ok: true, ...data }); }

function fail(code, message, status = 400, extra = {}) {
  return json({ ok: false, error: code, message, ...extra }, status);
}

function bytesToHex(bytes) {
  let out = '';
  for (let i = 0; i < bytes.length; i++) out += bytes[i].toString(16).padStart(2, '0');
  return out;
}

function randomHex(bytes = 24) {
  const buf = new Uint8Array(bytes);
  crypto.getRandomValues(buf);
  return bytesToHex(buf);
}

async function sha256Hex(text) {
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text));
  return bytesToHex(new Uint8Array(digest));
}

function nowISO(ts = Date.now()) { return new Date(ts).toISOString(); }

let sleepImpl = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function sleep(ms) {
  return sleepImpl(ms);
}

/** 테스트에서 대기 시간을 0으로 만들 때만 사용 */
export function __setSleepForTests(fn) {
  sleepImpl = fn || ((ms) => new Promise((resolve) => setTimeout(resolve, ms)));
}

function kv(env) {
  if (!env || !env.SB) {
    throw new HttpError(500, 'kv_missing', '서버에 KV(SB) 바인딩이 없습니다. wrangler.toml 또는 대시보드에서 KV 네임스페이스를 연결해 주세요.');
  }
  return env.SB;
}

class HttpError extends Error {
  constructor(status, code, message, extra) {
    super(message);
    this.status = status;
    this.code = code;
    this.extra = extra || {};
  }
}

/* ---------------------------------------------------------------- CORS */

function appOrigins(env) {
  const raw = (env && env.APP_ORIGIN) || DEFAULT_APP_ORIGIN;
  return String(raw).split(',').map((s) => s.trim()).filter(Boolean);
}

function isAllowedOrigin(origin, env) {
  if (!origin) return false;
  const list = appOrigins(env);
  for (const item of list) {
    if (item === origin) return true;
    // https://zin3377.github.io/sns-boost-app 처럼 경로까지 적힌 경우 origin만 비교
    try { if (new URL(item).origin === origin) return true; } catch (e) { /* noop */ }
  }
  return /^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/.test(origin);
}

function corsHeaders(request, env) {
  const origin = request.headers.get('Origin') || '';
  const headers = {
    'access-control-allow-methods': 'GET, POST, DELETE, OPTIONS',
    'access-control-allow-headers': 'content-type, authorization',
    'access-control-max-age': '86400',
    vary: 'Origin',
  };
  if (isAllowedOrigin(origin, env)) headers['access-control-allow-origin'] = origin;
  return headers;
}

function withCors(response, request, env) {
  const headers = new Headers(response.headers);
  const extra = corsHeaders(request, env);
  for (const key of Object.keys(extra)) headers.set(key, extra[key]);
  return new Response(response.body, { status: response.status, statusText: response.statusText, headers });
}

/* ---------------------------------------------------------------- 주소 */

function publicBase(env, request) {
  const configured = (env && env.PUBLIC_BASE_URL) || '';
  if (configured) return configured.replace(/\/+$/, '');
  const url = new URL(request.url);
  return `${url.protocol}//${url.host}`;
}

function defaultReturn(env) {
  const first = appOrigins(env)[0] || DEFAULT_APP_ORIGIN;
  return first.replace(/\/+$/, '') + '/';
}

/** OAuth 후 돌아갈 주소 검증 — 허용된 앱 주소가 아니면 기본값으로 (오픈 리다이렉트 방지) */
function safeReturnUrl(env, candidate) {
  if (!candidate) return defaultReturn(env);
  let parsed;
  try { parsed = new URL(candidate); } catch (e) { return defaultReturn(env); }
  if (parsed.protocol !== 'https:' && parsed.protocol !== 'http:') return defaultReturn(env);
  if (!isAllowedOrigin(parsed.origin, env)) return defaultReturn(env);
  return parsed.toString();
}

function redirectWithHash(target, params) {
  const hash = new URLSearchParams(params).toString();
  const base = target.split('#')[0];
  return Response.redirect(base + '#' + hash, 302);
}

/* ---------------------------------------------------------------- 프로바이더 설정 */

function providerConfig(provider, env) {
  if (provider === 'threads') {
    const appId = env && env.THREADS_APP_ID;
    const appSecret = env && env.THREADS_APP_SECRET;
    if (!appId || !appSecret) return null;
    return { appId, appSecret };
  }
  if (provider === 'instagram') {
    const appId = env && env.IG_APP_ID;
    const appSecret = env && env.IG_APP_SECRET;
    if (!appId || !appSecret) return null;
    return { appId, appSecret };
  }
  return null;
}

function configuredProviders(env) {
  return {
    threads: !!providerConfig('threads', env),
    instagram: !!providerConfig('instagram', env),
  };
}

/* ---------------------------------------------------------------- Meta API 호출 */

async function graphRequest(url, { method = 'GET', params = null, accessToken = null } = {}) {
  const headers = {};
  let body;
  if (params) {
    const form = new URLSearchParams();
    for (const key of Object.keys(params)) {
      const value = params[key];
      if (value === undefined || value === null || value === '') continue;
      form.set(key, String(value));
    }
    if (accessToken) form.set('access_token', accessToken);
    body = form.toString();
    headers['content-type'] = 'application/x-www-form-urlencoded';
  } else if (accessToken && method === 'GET') {
    const u = new URL(url);
    u.searchParams.set('access_token', accessToken);
    url = u.toString();
  }

  let response;
  try {
    response = await fetch(url, { method, headers, body });
  } catch (e) {
    throw new HttpError(502, 'upstream_unreachable', `${PROVIDER_LABEL.threads} API에 연결하지 못했습니다 (${e && e.message ? e.message : 'network'})`);
  }
  let data = null;
  try { data = await response.json(); } catch (e) { data = null; }
  if (!response.ok || (data && data.error)) {
    const err = (data && (data.error || {})) || {};
    const message = err.message || (data && data.error_message) || `HTTP ${response.status}`;
    throw new HttpError(502, 'provider_error', message, {
      provider_status: response.status,
      provider_code: err.code,
    });
  }
  return data || {};
}

const GRAPH_ERROR_KO = {
  190: '연결이 만료됐어요. 설정에서 계정을 다시 연결해 주세요.',
  4: '잠시 호출이 너무 많았어요. 몇 분 뒤 다시 시도해 주세요.',
  17: '잠시 호출이 너무 많았어요. 몇 분 뒤 다시 시도해 주세요.',
  32: '잠시 호출이 너무 많았어요. 몇 분 뒤 다시 시도해 주세요.',
  9: '게시 권한이 부족해요. 계정을 다시 연결해 주세요.',
  100: '요청 값이 올바르지 않아요.',
};

function friendlyError(err) {
  if (!err) return '알 수 없는 오류가 발생했어요.';
  if (err instanceof HttpError) {
    if (err.code === 'provider_error') {
      const ko = GRAPH_ERROR_KO[err.extra && err.extra.provider_code];
      return ko || err.message;
    }
    return err.message;
  }
  return err.message || String(err);
}

/* ---------------------------------------------------------------- OAuth */

async function startOAuth(provider, request, env) {
  const cfg = providerConfig(provider, env);
  if (!cfg) {
    const ret = safeReturnUrl(env, new URL(request.url).searchParams.get('return'));
    return redirectWithHash(ret, { sb_error: `${PROVIDER_LABEL[provider]} 앱 키가 서버에 설정되지 않았어요`, sb_provider: provider });
  }
  const url = new URL(request.url);
  const ret = safeReturnUrl(env, url.searchParams.get('return'));
  const state = randomHex(16);
  await kv(env).put(`state:${state}`, JSON.stringify({ provider, ret }), { expirationTtl: STATE_TTL });

  const params = new URLSearchParams({
    client_id: cfg.appId,
    redirect_uri: `${publicBase(env, request)}/auth/${provider}/callback`,
    response_type: 'code',
    scope: SCOPES[provider],
    state,
  });
  if (provider === 'instagram') params.set('enable_fb_login', 'false');

  const authorize = provider === 'threads' ? THREADS_AUTHORIZE : IG_AUTHORIZE;
  return Response.redirect(`${authorize}?${params.toString()}`, 302);
}

async function exchangeThreadsCode(code, redirectUri, cfg) {
  const short = await graphRequest(`${THREADS_GRAPH}/oauth/access_token`, {
    method: 'POST',
    params: {
      client_id: cfg.appId,
      client_secret: cfg.appSecret,
      grant_type: 'authorization_code',
      redirect_uri: redirectUri,
      code,
    },
  });
  const accessToken = short.access_token;
  const userId = short.user_id ? String(short.user_id) : '';
  if (!accessToken) throw new HttpError(502, 'provider_error', 'Threads 토큰을 받지 못했어요.');

  let longToken = accessToken;
  let expiresIn = 3600;
  try {
    const long = await graphRequest(`${THREADS_GRAPH}/access_token`, {
      params: { grant_type: 'th_exchange_token', client_secret: cfg.appSecret, access_token: accessToken },
    });
    if (long.access_token) {
      longToken = long.access_token;
      expiresIn = Number(long.expires_in || 60 * 24 * 60 * 60);
    }
  } catch (e) {
    // 장기 토큰 교환 실패는 치명적이지 않음(단기 토큰 1시간) — 프로필로 검증은 계속
  }

  const profile = await graphRequest(`${THREADS_GRAPH}/v1.0/me`, {
    params: { fields: 'id,username,threads_profile_picture_url' },
    accessToken: longToken,
  });
  return {
    provider: 'threads',
    access_token: longToken,
    user_id: String(profile.id || userId),
    username: profile.username || '',
    picture: profile.threads_profile_picture_url || '',
    expires_at: Date.now() + expiresIn * 1000,
  };
}

async function exchangeInstagramCode(code, redirectUri, cfg) {
  const short = await graphRequest(`${IG_API}/oauth/access_token`, {
    method: 'POST',
    params: {
      client_id: cfg.appId,
      client_secret: cfg.appSecret,
      grant_type: 'authorization_code',
      redirect_uri: redirectUri,
      code,
    },
  });
  const accessToken = short.access_token;
  const userId = short.user_id ? String(short.user_id) : '';
  if (!accessToken) throw new HttpError(502, 'provider_error', 'Instagram 토큰을 받지 못했어요.');

  let longToken = accessToken;
  let expiresIn = 3600;
  try {
    const long = await graphRequest(`${IG_GRAPH}/access_token`, {
      params: { grant_type: 'ig_exchange_token', client_secret: cfg.appSecret, access_token: accessToken },
    });
    if (long.access_token) {
      longToken = long.access_token;
      expiresIn = Number(long.expires_in || 60 * 24 * 60 * 60);
    }
  } catch (e) { /* 단기 토큰으로 계속 */ }

  const profile = await graphRequest(`${IG_GRAPH}/${IG_VERSION}/me`, {
    params: { fields: 'user_id,username,name,profile_picture_url' },
    accessToken: longToken,
  });
  return {
    provider: 'instagram',
    access_token: longToken,
    user_id: String(profile.user_id || profile.id || userId),
    username: profile.username || '',
    picture: profile.profile_picture_url || '',
    expires_at: Date.now() + expiresIn * 1000,
  };
}

async function finishOAuth(provider, request, env) {
  const url = new URL(request.url);
  const state = url.searchParams.get('state') || '';
  let stateData = null;
  if (state) {
    const raw = await kv(env).get(`state:${state}`);
    if (raw) { try { stateData = JSON.parse(raw); } catch (e) { stateData = null; } }
    await kv(env).delete(`state:${state}`);
  }
  const ret = safeReturnUrl(env, stateData && stateData.ret);

  const providerError = url.searchParams.get('error');
  if (providerError) {
    const desc = url.searchParams.get('error_description') || '';
    return redirectWithHash(ret, {
      sb_error: providerError === 'access_denied' ? '연결을 취소하셨어요' : (desc || '연결에 실패했어요'),
      sb_provider: provider,
    });
  }

  const code = (url.searchParams.get('code') || '').replace(/#_$/, '');
  if (!code) {
    return redirectWithHash(ret, { sb_error: '인증 코드를 받지 못했어요. 다시 시도해 주세요', sb_provider: provider });
  }

  const cfg = providerConfig(provider, env);
  if (!cfg) {
    return redirectWithHash(ret, { sb_error: `${PROVIDER_LABEL[provider]} 앱 키가 서버에 설정되지 않았어요`, sb_provider: provider });
  }

  try {
    const redirectUri = `${publicBase(env, request)}/auth/${provider}/callback`;
    const account = provider === 'threads'
      ? await exchangeThreadsCode(code, redirectUri, cfg)
      : await exchangeInstagramCode(code, redirectUri, cfg);

    const created = await createSession(env, { [provider]: account });
    return redirectWithHash(ret, { sb_link: created.token, sb_provider: provider, sb_user: account.username || '' });
  } catch (err) {
    return redirectWithHash(ret, { sb_error: friendlyError(err), sb_provider: provider });
  }
}

/* ---------------------------------------------------------------- 세션 */

async function createSession(env, accounts) {
  const token = 'sb_' + randomHex(24);
  const key = await sha256Hex(token);
  const record = {
    created_at: Date.now(),
    updated_at: Date.now(),
    accounts: accounts || {},
  };
  await kv(env).put(`sess:${key}`, JSON.stringify(record), { expirationTtl: SESSION_TTL });
  return { token, key, record };
}

async function saveSession(env, key, record) {
  record.updated_at = Date.now();
  await kv(env).put(`sess:${key}`, JSON.stringify(record), { expirationTtl: SESSION_TTL });
}

async function loadSession(env, token) {
  if (!token) return null;
  const key = await sha256Hex(token);
  const raw = await kv(env).get(`sess:${key}`);
  if (!raw) return null;
  let record;
  try { record = JSON.parse(raw); } catch (e) { return null; }
  return { token, key, record };
}

function sessionTokenFrom(request, body) {
  const auth = request.headers.get('authorization') || '';
  if (/^Bearer\s+/i.test(auth)) return auth.replace(/^Bearer\s+/i, '').trim();
  if (body && typeof body.session === 'string' && body.session) return body.session.trim();
  return '';
}

function publicAccounts(record) {
  const out = { threads: { connected: false }, instagram: { connected: false } };
  const accounts = (record && record.accounts) || {};
  for (const provider of ['threads', 'instagram']) {
    const acct = accounts[provider];
    if (acct && acct.access_token) {
      out[provider] = {
        connected: true,
        username: acct.username || '',
        user_id: acct.user_id || '',
        expires_at: acct.expires_at || null,
        linked_at: acct.linked_at || null,
        expires_in_days: acct.expires_at ? Math.max(0, Math.round((acct.expires_at - Date.now()) / 86400000)) : null,
      };
    }
  }
  return out;
}

/* ---------------------------------------------------------------- 토큰 갱신 */

async function refreshAccount(provider, acct, env) {
  const cfg = providerConfig(provider, env);
  if (!cfg || !acct || !acct.access_token) return acct;
  const refreshed = provider === 'threads'
    ? await graphRequest(`${THREADS_GRAPH}/refresh_access_token`, {
      params: { grant_type: 'th_refresh_token', access_token: acct.access_token },
    })
    : await graphRequest(`${IG_GRAPH}/refresh_access_token`, {
      params: { grant_type: 'ig_refresh_token', access_token: acct.access_token },
    });
  if (!refreshed.access_token) return acct;
  return {
    ...acct,
    access_token: refreshed.access_token,
    expires_at: Date.now() + Number(refreshed.expires_in || 60 * 24 * 60 * 60) * 1000,
    refreshed_at: Date.now(),
  };
}

/* ---------------------------------------------------------------- 발행 */

function clampText(text, limit) {
  const value = String(text || '');
  if (value.length <= limit) return value;
  return value.slice(0, limit - 1) + '…';
}

async function waitForContainer(baseUrl, containerId, accessToken, provider) {
  const fields = provider === 'instagram' ? 'status_code,status' : 'status,error_message';
  for (let attempt = 0; attempt < 6; attempt++) {
    await sleep(attempt === 0 ? 1200 : 1600);
    let data;
    try {
      data = await graphRequest(`${baseUrl}/${containerId}`, { params: { fields }, accessToken });
    } catch (e) {
      return; // 상태 조회 실패는 발행을 막지 않음
    }
    const status = String(data.status_code || data.status || '').toUpperCase();
    if (status === 'FINISHED' || status === 'PUBLISHED' || status === 'READY') return;
    if (status === 'ERROR' || status === 'EXPIRED') {
      throw new HttpError(502, 'provider_error', data.error_message || '이미지 처리에 실패했어요. 잠시 뒤 다시 시도해 주세요.');
    }
  }
}

async function publishThreads(acct, { text, imageUrl }) {
  if (!acct || !acct.access_token) throw new HttpError(400, 'not_connected', 'Threads 계정이 연결되어 있지 않아요.');
  const uid = acct.user_id;
  if (!uid) throw new HttpError(400, 'not_connected', 'Threads 사용자 ID가 없어요. 계정을 다시 연결해 주세요.');

  const body = imageUrl
    ? { media_type: 'IMAGE', image_url: imageUrl, text: clampText(text, THREADS_TEXT_LIMIT) }
    : { media_type: 'TEXT', text: clampText(text, THREADS_TEXT_LIMIT) };

  const container = await graphRequest(`${THREADS_GRAPH}/v1.0/${uid}/threads`, {
    method: 'POST', params: body, accessToken: acct.access_token,
  });
  if (!container.id) throw new HttpError(502, 'provider_error', 'Threads가 게시물을 준비하지 못했어요.');
  await waitForContainer(`${THREADS_GRAPH}/v1.0`, container.id, acct.access_token, 'threads');

  const published = await graphRequest(`${THREADS_GRAPH}/v1.0/${uid}/threads_publish`, {
    method: 'POST', params: { creation_id: container.id }, accessToken: acct.access_token,
  });
  return {
    channel: 'threads', ok: true, id: published.id || '',
    url: acct.username ? `https://www.threads.com/@${acct.username}` : 'https://www.threads.com/',
  };
}

async function publishInstagram(acct, { text, imageUrl }) {
  if (!acct || !acct.access_token) throw new HttpError(400, 'not_connected', 'Instagram 계정이 연결되어 있지 않아요.');
  const uid = acct.user_id;
  if (!uid) throw new HttpError(400, 'not_connected', 'Instagram 사용자 ID가 없어요. 계정을 다시 연결해 주세요.');
  if (!imageUrl) {
    throw new HttpError(400, 'image_required', '인스타그램은 사진(카드 이미지)이 있어야 발행할 수 있어요.');
  }

  const container = await graphRequest(`${IG_GRAPH}/${IG_VERSION}/${uid}/media`, {
    method: 'POST',
    params: { image_url: imageUrl, caption: clampText(text, IG_CAPTION_LIMIT) },
    accessToken: acct.access_token,
  });
  if (!container.id) throw new HttpError(502, 'provider_error', 'Instagram이 게시물을 준비하지 못했어요.');
  await waitForContainer(`${IG_GRAPH}/${IG_VERSION}`, container.id, acct.access_token, 'instagram');

  const published = await graphRequest(`${IG_GRAPH}/${IG_VERSION}/${uid}/media_publish`, {
    method: 'POST', params: { creation_id: container.id }, accessToken: acct.access_token,
  });
  return {
    channel: 'instagram', ok: true, id: published.id || '',
    url: acct.username ? `https://www.instagram.com/${acct.username}` : 'https://www.instagram.com/',
  };
}

const TARGETS = ['threads', 'instagram'];

function normalizeTargets(input) {
  const list = Array.isArray(input) ? input : (input ? String(input).split(',') : []);
  const out = [];
  for (const item of list) {
    const name = String(item).trim().toLowerCase();
    if (TARGETS.includes(name) && !out.includes(name)) out.push(name);
  }
  return out;
}

/** 세션의 계정 + 요청에 실린 직접 토큰을 합쳐 대상별 계정을 만든다 */
function resolveAccounts(body, session, targets) {
  const resolved = {};
  const direct = (body && body.tokens) || {};
  for (const provider of targets) {
    const fromBody = direct[provider];
    if (fromBody && fromBody.access_token) {
      resolved[provider] = {
        access_token: String(fromBody.access_token),
        user_id: fromBody.user_id ? String(fromBody.user_id) : (fromBody.id ? String(fromBody.id) : ''),
        username: fromBody.username || '',
      };
      continue;
    }
    const acct = session && session.record && session.record.accounts && session.record.accounts[provider];
    if (acct && acct.access_token) resolved[provider] = acct;
  }
  return resolved;
}

async function runPublish(accounts, targets, payload) {
  const results = [];
  for (const provider of targets) {
    const acct = accounts[provider];
    if (!acct) {
      results.push({ channel: provider, ok: false, error: 'not_connected', message: `${PROVIDER_LABEL[provider]} 계정이 연결되어 있지 않아요.` });
      continue;
    }
    const text = (provider === 'threads' && payload.text_threads) || (provider === 'instagram' && payload.text_instagram) || payload.text || '';
    const imageUrl = provider === 'instagram' ? (payload.image_url_instagram || payload.image_url) : (payload.image_url_threads || payload.image_url);
    try {
      const out = provider === 'threads'
        ? await publishThreads(acct, { text, imageUrl })
        : await publishInstagram(acct, { text, imageUrl });
      results.push(out);
    } catch (err) {
      results.push({ channel: provider, ok: false, error: err.code || 'error', message: friendlyError(err) });
    }
  }
  const okAny = results.some((r) => r.ok);
  return { ok: okAny, results };
}

/* ---------------------------------------------------------------- 미디어 */

function decodeBase64(input) {
  let raw = String(input || '').trim();
  const match = raw.match(/^data:([^;,]+)?;base64,(.*)$/s);
  let mime = 'image/png';
  if (match) {
    if (match[1]) mime = match[1];
    raw = match[2];
  }
  raw = raw.replace(/\s+/g, '');
  if (!raw) throw new HttpError(400, 'bad_request', '이미지 데이터가 비어 있어요.');
  if (raw.length > MAX_MEDIA_BYTES) throw new HttpError(413, 'too_large', '이미지가 너무 커요(8MB 이하).');
  let binary;
  try { binary = atob(raw); } catch (e) { throw new HttpError(400, 'bad_request', '이미지 데이터를 읽지 못했어요(base64 아님).'); }
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
  if (!bytes.length) throw new HttpError(400, 'bad_request', '이미지 데이터가 비어 있어요.');
  return { bytes, mime, b64: raw };
}

async function saveMedia(env, { bytes, mime, b64 }) {
  const id = randomHex(16);
  const key = `media/${id}`;
  if (env.MEDIA && env.MEDIA.put) {
    await env.MEDIA.put(key, bytes, { httpMetadata: { contentType: mime, cacheControl: 'public, max-age=31536000, immutable' } });
  } else {
    await kv(env).put(`media:${id}`, JSON.stringify({ mime, b64, created_at: Date.now() }), { expirationTtl: 60 * 60 * 24 * 30 });
  }
  return { id, key };
}

async function loadMedia(env, id) {
  if (env.MEDIA && env.MEDIA.get) {
    const object = await env.MEDIA.get(`media/${id}`);
    if (!object) return null;
    const mime = (object.httpMetadata && object.httpMetadata.contentType) || 'image/png';
    return { mime, bytes: new Uint8Array(await object.arrayBuffer()) };
  }
  const raw = await kv(env).get(`media:${id}`);
  if (!raw) return null;
  let record;
  try { record = JSON.parse(raw); } catch (e) { return null; }
  const binary = atob(record.b64);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
  return { mime: record.mime || 'image/png', bytes };
}

/* ---------------------------------------------------------------- 예약 */

function scheduleKey(owner) { return `owner:${owner}`; }

async function addSchedule(env, { owner, manage_key, targets, payload, when, repeatDays }) {
  const id = randomHex(8);
  const record = {
    id,
    owner,
    manage_key,
    targets,
    text: payload.text || '',
    text_threads: payload.text_threads || '',
    text_instagram: payload.text_instagram || '',
    image_url: payload.image_url || '',
    image_url_threads: payload.image_url_threads || '',
    image_url_instagram: payload.image_url_instagram || '',
    when,
    repeat_days: repeatDays || 0,
    status: 'pending',
    created_at: Date.now(),
    attempts: 0,
    results: null,
    tokens: payload.tokens && Object.keys(payload.tokens).length ? payload.tokens : null,
    session_key: payload.session_key || null,
  };
  await kv(env).put(`sched:${id}`, JSON.stringify(record));
  const indexRaw = await kv(env).get(scheduleKey(owner));
  let index = [];
  if (indexRaw) { try { index = JSON.parse(indexRaw) || []; } catch (e) { index = []; } }
  if (!index.includes(id)) index.push(id);
  await kv(env).put(scheduleKey(owner), JSON.stringify(index));
  return record;
}

async function listSchedules(env, owner) {
  const indexRaw = await kv(env).get(scheduleKey(owner));
  let index = [];
  if (indexRaw) { try { index = JSON.parse(indexRaw) || []; } catch (e) { index = []; } }
  const items = [];
  const alive = [];
  for (const id of index) {
    const raw = await kv(env).get(`sched:${id}`);
    if (!raw) continue;
    let record;
    try { record = JSON.parse(raw); } catch (e) { continue; }
    const expired = record.status === 'done' && !record.repeat_days && Date.now() - record.when > 7 * 86400000;
    if (record.status === 'deleted' || expired) continue;
    alive.push(id);
    items.push({
      id: record.id,
      when: record.when,
      targets: record.targets,
      text: record.text,
      image_url: record.image_url,
      status: record.status,
      repeat_days: record.repeat_days,
      results: record.results,
      created_at: record.created_at,
    });
  }
  items.sort((a, b) => a.when - b.when);
  return { items, index: alive };
}

async function deleteSchedule(env, id, { session, manageKey }) {
  const raw = await kv(env).get(`sched:${id}`);
  if (!raw) throw new HttpError(404, 'not_found', '예약을 찾지 못했어요.');
  let record;
  try { record = JSON.parse(raw); } catch (e) { throw new HttpError(500, 'bad_record', '예약 정보를 읽지 못했어요.'); }
  const bySession = session && record.owner === `sess:${session.key}`;
  const byKey = manageKey && record.manage_key === manageKey;
  if (!bySession && !byKey) throw new HttpError(403, 'forbidden', '이 예약을 취소할 권한이 없어요.');
  await kv(env).delete(`sched:${id}`);
  const indexRaw = await kv(env).get(scheduleKey(record.owner));
  if (indexRaw) {
    let index = [];
    try { index = JSON.parse(indexRaw) || []; } catch (e) { index = []; }
    await kv(env).put(scheduleKey(record.owner), JSON.stringify(index.filter((x) => x !== id)));
  }
  return record;
}

async function publishScheduledRecord(env, record) {
  const session = record.session_key
    ? { key: record.session_key, record: JSON.parse(await kv(env).get(`sess:${record.session_key}`) || 'null') }
    : null;
  const accounts = resolveAccounts({ tokens: record.tokens || {} }, session, record.targets);
  const outcome = await runPublish(accounts, record.targets, record);
  return outcome;
}

/** Cron: 예약 발행 + 토큰 갱신 */
async function runScheduledQueue(env, now = Date.now()) {
  const store = kv(env);
  const summary = { checked: 0, published: 0, failed: 0, refreshed: 0 };
  let cursor = undefined;
  const due = [];
  for (let page = 0; page < 10; page++) {
    const listing = await store.list({ prefix: 'sched:', cursor });
    for (const entry of listing.keys || []) {
      summary.checked++;
      const raw = await store.get(entry.name);
      if (!raw) continue;
      let record;
      try { record = JSON.parse(raw); } catch (e) { continue; }
      if (record.status !== 'pending') continue;
      if (record.when <= now) due.push(record);
    }
    cursor = listing.cursor;
    if (!listing.list_complete || !cursor) break;
  }

  due.sort((a, b) => a.when - b.when);
  for (const record of due.slice(0, MAX_POSTS_PER_CRON)) {
    if (record.when < now - LATE_GRACE_MS) {
      record.status = 'missed';
      await store.put(`sched:${record.id}`, JSON.stringify(record));
      continue;
    }
    record.attempts = (record.attempts || 0) + 1;
    let outcome;
    try {
      outcome = await publishScheduledRecord(env, record);
    } catch (err) {
      outcome = { ok: false, results: [{ channel: 'all', ok: false, error: err.code || 'error', message: friendlyError(err) }] };
    }
    record.results = outcome.results;
    record.published_at = Date.now();
    if (outcome.ok) {
      summary.published++;
      if (record.repeat_days) {
        record.when = record.when + record.repeat_days * 86400000;
        record.status = 'pending';
        record.last_published_at = Date.now();
      } else {
        record.status = 'done';
      }
    } else {
      const retryable = record.attempts < 2;
      record.status = retryable ? 'pending' : 'failed';
      if (retryable) record.retry_at = Date.now() + 10 * 60000;
      // 재시도 대기 중에는 다음 크론에서 when을 재시도 시각으로 밀어둔다
      if (retryable) record.when = Math.max(record.when, Date.now() + 10 * 60000);
      summary.failed++;
    }
    await store.put(`sched:${record.id}`, JSON.stringify(record));
  }

  // 토큰 만료 임박 갱신 (7일 이내)
  let scursor = undefined;
  let refreshedCount = 0;
  for (let page = 0; page < 3 && refreshedCount < MAX_REFRESH_PER_CRON; page++) {
    const listing = await store.list({ prefix: 'sess:', cursor: scursor });
    for (const entry of listing.keys || []) {
      const raw = await store.get(entry.name);
      if (!raw) continue;
      let record;
      try { record = JSON.parse(raw); } catch (e) { continue; }
      let changed = false;
      for (const provider of TARGETS) {
        const acct = record.accounts && record.accounts[provider];
        if (!acct || !acct.access_token || !acct.expires_at) continue;
        if (acct.expires_at - now > 7 * 86400000) continue;
        try {
          const next = await refreshAccount(provider, acct, env);
          record.accounts[provider] = next;
          changed = true;
          refreshedCount++;
          summary.refreshed++;
        } catch (e) {
          record.accounts[provider] = { ...acct, refresh_error: friendlyError(e), refresh_failed_at: Date.now() };
          changed = true;
        }
      }
      if (changed) await store.put(entry.name, JSON.stringify(record));
    }
    scursor = listing.cursor;
    if (!listing.list_complete || !scursor) break;
  }

  return summary;
}

/* ---------------------------------------------------------------- 라우트 */

async function readJson(request) {
  const type = request.headers.get('content-type') || '';
  if (!type.includes('application/json')) {
    throw new HttpError(415, 'unsupported_media_type', 'Content-Type: application/json 으로 보내주세요.');
  }
  const text = await request.text();
  if (!text) return {};
  try { return JSON.parse(text); } catch (e) { throw new HttpError(400, 'bad_json', '요청 본문(JSON)을 읽지 못했어요.'); }
}

async function handleAuthSession(request, env, body) {
  const token = sessionTokenFrom(request, body);
  const session = await loadSession(env, token);
  if (!session) throw new HttpError(401, 'no_session', '연결 정보가 없어요. 설정에서 계정을 다시 연결해 주세요.');
  return session;
}

async function handle(request, env) {
  const url = new URL(request.url);
  const path = url.pathname.replace(/\/+$/, '') || '/';
  const method = request.method.toUpperCase();

  if (path === '/' || path === '/health') {
    const providers = configuredProviders(env);
    return ok({
      service: 'snsboost-api',
      version: VERSION,
      time: nowISO(),
      providers,
      ready: providers.threads || providers.instagram,
      app_origin: appOrigins(env),
    });
  }

  if (path === '/auth/threads/start') return startOAuth('threads', request, env);
  if (path === '/auth/instagram/start') return startOAuth('instagram', request, env);
  if (path === '/auth/threads/callback') return finishOAuth('threads', request, env);
  if (path === '/auth/instagram/callback') return finishOAuth('instagram', request, env);

  if (path === '/api/session') {
    const token = sessionTokenFrom(request, null);
    const session = await loadSession(env, token);
    if (!session) return json({ ok: false, error: 'no_session', message: '연결된 계정이 없어요.', accounts: publicAccounts(null) }, 200);
    return ok({ accounts: publicAccounts(session.record), provider: session.record.provider || null });
  }

  if (path === '/auth/logout' && method === 'POST') {
    const body = await readJson(request).catch(() => ({}));
    const token = sessionTokenFrom(request, body);
    const session = await loadSession(env, token);
    if (session) await kv(env).delete(`sess:${session.key}`);
    return ok({ unlinked: true });
  }

  if (path === '/api/unlink' && method === 'POST') {
    const body = await readJson(request);
    const session = await handleAuthSession(request, env, body);
    const providerName = String(body.provider || '').toLowerCase();
    if (!TARGETS.includes(providerName)) return fail('bad_request', 'provider는 threads 또는 instagram 이어야 해요.');
    delete session.record.accounts[providerName];
    await saveSession(env, session.key, session.record);
    return ok({ accounts: publicAccounts(session.record) });
  }

  if (path === '/api/accounts' && method === 'POST') {
    const body = await readJson(request);
    const token = sessionTokenFrom(request, body);
    const session = await loadSession(env, token);
    const targets = normalizeTargets(body.targets || TARGETS);
    const accounts = resolveAccounts(body, session, targets);
    const out = {};
    for (const providerName of targets) {
      const acct = accounts[providerName];
      if (!acct) { out[providerName] = { connected: false }; continue; }
      try {
        const profile = providerName === 'threads'
          ? await graphRequest(`${THREADS_GRAPH}/v1.0/me`, { params: { fields: 'id,username' }, accessToken: acct.access_token })
          : await graphRequest(`${IG_GRAPH}/${IG_VERSION}/me`, { params: { fields: 'user_id,username' }, accessToken: acct.access_token });
        out[providerName] = {
          connected: true,
          username: profile.username || acct.username || '',
          user_id: String(profile.id || profile.user_id || acct.user_id || ''),
        };
      } catch (err) {
        out[providerName] = { connected: false, error: friendlyError(err) };
      }
    }
    return ok({ accounts: out });
  }

  if (path === '/api/media' && method === 'POST') {
    const body = await readJson(request);
    const decoded = decodeBase64(body.data || body.base64 || '');
    const saved = await saveMedia(env, decoded);
    const ext = decoded.mime.includes('jpeg') ? 'jpg' : 'png';
    return ok({
      id: saved.id,
      url: `${publicBase(env, request)}/media/${saved.id}.${ext}`,
      mime: decoded.mime,
      bytes: decoded.bytes.length,
    });
  }

  if (path.startsWith('/media/') && method === 'GET') {
    const name = path.slice('/media/'.length);
    const match = name.match(/^([a-f0-9]{8,64})\.(png|jpg|jpeg|webp)$/i);
    if (!match) return new Response('not found', { status: 404 });
    const media = await loadMedia(env, match[1]);
    if (!media) return new Response('not found', { status: 404 });
    return new Response(media.bytes, {
      status: 200,
      headers: {
        'content-type': media.mime || 'image/png',
        'content-length': String(media.bytes.length),
        'cache-control': 'public, max-age=31536000, immutable',
        'access-control-allow-origin': '*',
      },
    });
  }

  if (path === '/api/publish' && method === 'POST') {
    const body = await readJson(request);
    const targets = normalizeTargets(body.targets || TARGETS);
    if (!targets.length) return fail('bad_request', 'targets에 threads 또는 instagram 을 넣어 주세요.');
    const session = await loadSession(env, sessionTokenFrom(request, body));
    const accounts = resolveAccounts(body, session, targets);
    const anyAccount = Object.keys(accounts).length > 0;
    if (!anyAccount) {
      return fail('not_connected', '연결된 계정이 없어요. 설정 → SNS 자동연동에서 계정을 연결해 주세요.', 400, {
        hint: 'connect_account',
      });
    }

    let imageUrl = body.image_url || '';
    if (!imageUrl && body.image_id) {
      imageUrl = `${publicBase(env, request)}/media/${body.image_id}.png`;
    }
    const payload = {
      text: body.text || '',
      text_threads: body.text_threads || '',
      text_instagram: body.text_instagram || '',
      image_url: imageUrl,
    };
    const result = await runPublish(accounts, targets, payload);
    return json({ ok: result.ok, results: result.results, image_url: imageUrl }, result.ok ? 200 : 502);
  }

  if (path === '/api/schedule' && method === 'POST') {
    const body = await readJson(request);
    const targets = normalizeTargets(body.targets || TARGETS);
    if (!targets.length) return fail('bad_request', 'targets에 threads 또는 instagram 을 넣어 주세요.');
    const session = await loadSession(env, sessionTokenFrom(request, body));
    const accounts = resolveAccounts(body, session, targets);
    if (!Object.keys(accounts).length) {
      return fail('not_connected', '연결된 계정이 없어요. 설정 → SNS 자동연동에서 계정을 연결해 주세요.', 400, { hint: 'connect_account' });
    }

    let when = body.when;
    if (typeof when === 'string') {
      const parsed = Date.parse(when);
      when = Number.isNaN(parsed) ? NaN : parsed;
    } else if (typeof when === 'number' && when < 1e12) {
      // 초 단위로 들어온 경우 보정
      when = when * 1000;
    }
    if (!Number.isFinite(when)) return fail('bad_request', 'when(발행 시각)이 올바르지 않아요. ISO 문자열이나 epoch ms로 보내주세요.');
    if (when < Date.now() - 60000) return fail('bad_request', '이미 지난 시각이에요. 앞으로의 시각을 골라 주세요.');

    let imageUrl = body.image_url || '';
    if (!imageUrl && body.image_id) imageUrl = `${publicBase(env, request)}/media/${body.image_id}.png`;

    const owner = session ? `sess:${session.key}` : `direct:${await sha256Hex((accounts[targets[0]] || {}).access_token || randomHex(8))}`;
    const manageKey = randomHex(16);
    const record = await addSchedule(env, {
      owner,
      manage_key: manageKey,
      targets,
      when,
      repeatDays: Math.max(0, Math.min(30, parseInt(body.repeat_days, 10) || 0)),
      payload: {
        text: body.text || '',
        text_threads: body.text_threads || '',
        text_instagram: body.text_instagram || '',
        image_url: imageUrl,
        tokens: session ? null : body.tokens || null,
        session_key: session ? session.key : null,
      },
    });

    return ok({
      id: record.id,
      when: record.when,
      when_iso: nowISO(record.when),
      manage_key: manageKey,
      targets: record.targets,
      repeat_days: record.repeat_days,
    });
  }

  if (path === '/api/schedule' && method === 'GET') {
    const session = await loadSession(env, sessionTokenFrom(request, null));
    if (!session) return fail('no_session', '연결된 계정이 없어요.', 401);
    const list = await listSchedules(env, `sess:${session.key}`);
    return ok({ items: list.items });
  }

  if (path.startsWith('/api/schedule/') && method === 'DELETE') {
    const id = path.slice('/api/schedule/'.length);
    if (!/^[a-f0-9]{6,32}$/i.test(id)) return fail('bad_request', '예약 ID가 올바르지 않아요.');
    const session = await loadSession(env, sessionTokenFrom(request, null)) ||
      await loadSession(env, url.searchParams.get('session') || '');
    const manageKey = url.searchParams.get('key') || '';
    const record = await deleteSchedule(env, id, { session, manageKey });
    return ok({ id: record.id, deleted: true });
  }

  return fail('not_found', '없는 주소예요.', 404, { path });
}

/* ---------------------------------------------------------------- 엔트리 */

export async function workerFetch(request, env) {
  if (request.method === 'OPTIONS') {
    return new Response(null, { status: 204, headers: corsHeaders(request, env) });
  }
  try {
    const response = await handle(request, env);
    return withCors(response, request, env);
  } catch (err) {
    if (err instanceof HttpError) {
      return withCors(fail(err.code, err.message, err.status, err.extra), request, env);
    }
    return withCors(fail('server_error', friendlyError(err), 500), request, env);
  }
}

export async function workerScheduled(event, env) {
  const now = event && event.scheduledTime ? event.scheduledTime : Date.now();
  try {
    const summary = await runScheduledQueue(env, now);
    return summary;
  } catch (err) {
    return { ok: false, error: err && err.message ? err.message : String(err) };
  }
}

export default {
  fetch: workerFetch,
  scheduled: workerScheduled,
};

export { VERSION, SCOPES, safeReturnUrl, publicAccounts, clampText, normalizeTargets, runScheduledQueue };
/* 테스트에서 fetch / scheduled 이름으로 그대로 쓸 수 있게 */
export { workerFetch as fetch, workerScheduled as scheduled };
