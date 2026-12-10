/* SNS부스트 v3.2 — 서비스 워커 (오프라인 캐시)
 *
 * 원칙
 *  · 앱 껍데기(HTML·아이콘·샘플 사진)만 캐시합니다.
 *  · 앱 데이터는 브라우저 localStorage에만 있고 서버로 나가지 않습니다.
 *  · 새 버전을 올리면 예전 캐시를 지우고 다시 받습니다.
 */
const VERSION = 'snsboost-v3.2.7';
const SCOPE = new URL('./', self.location.href);
const SHELL = [
  '',
  'index.html',
  'manifest.json',
  'favicon.svg',
  'icons/icon-192.png',
  'icons/icon-512.png',
  'icons/icon-maskable-512.png',
  'samples/latte.jpg',
  'samples/bread.jpg',
  'samples/interior.jpg',
].map((p) => new URL(p, SCOPE).href);

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches
      .open(VERSION)
      .then((cache) => cache.addAll(SHELL))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== VERSION).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const request = event.request;
  if (request.method !== 'GET') return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  // 화면 이동: 네트워크 우선, 끊기면 캐시한 첫 화면
  if (request.mode === 'navigate') {
    event.respondWith(
      fetch(request)
        .then((response) => {
          if (response && response.ok) {
            const copy = response.clone();
            caches.open(VERSION).then((c) => c.put(new URL('index.html', SCOPE).href, copy)).catch(() => {});
          }
          return response;
        })
        .catch(() =>
          caches
            .match(new URL('index.html', SCOPE).href)
            .then((hit) => hit || caches.match(new URL('', SCOPE).href))
        )
    );
    return;
  }

  // 정적 파일: 캐시 우선 + 뒤에서 조용히 갱신
  event.respondWith(
    caches.match(request).then((cached) => {
      const network = fetch(request)
        .then((response) => {
          if (response && response.ok && response.type === 'basic') {
            const copy = response.clone();
            caches.open(VERSION).then((c) => c.put(request, copy)).catch(() => {});
          }
          return response;
        })
        .catch(() => null);
      if (cached) return cached;
      return network.then((r) => r || Response.error());
    })
  );
});
