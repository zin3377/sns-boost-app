# SNS부스트 자동발행 서버 (Cloudflare Worker)

웹앱(<https://zin3377.github.io/sns-boost-app/>)의 **설정 → SNS 자동연동**이 부르는 서버입니다.
사용자가 자기 Threads · Instagram 계정을 직접 연결하고, 카드를 실제로 발행하고, 예약 발행을
앱을 꺼 둔 상태에서도 처리합니다.

```
src/worker.js            Worker 본체 (외부 패키지 0 — Web API만 사용)
wrangler.toml            KV · Cron · 환경변수
test/worker.test.mjs     단위 테스트 34건 (node --test)
test/browser.html        Node 없이 브라우저에서 같은 테스트 실행
test/run-browser-tests.py Playwright로 헤드리스 실행 (CI/이 환경용)
```

## 1. 준비물

| 무엇 | 어디서 |
| --- | --- |
| Cloudflare 계정(무료) | <https://dash.cloudflare.com/sign-up> |
| Meta 개발자 앱 — Threads | <https://developers.facebook.com/apps> → 앱 만들기 → **Threads** 추가 |
| Meta 개발자 앱 — Instagram | 같은 대시보드 → **Instagram** 제품 추가 (Instagram 로그인) |

## 2. 배포 (CLI)

```bash
cd server
npm install                                  # wrangler 설치 (npx만 써도 됨)
npx wrangler login

npx wrangler kv namespace create SB          # 나온 id를 wrangler.toml [[kv_namespaces]] id에 붙여넣기

npx wrangler secret put THREADS_APP_ID
npx wrangler secret put THREADS_APP_SECRET
npx wrangler secret put IG_APP_ID
npx wrangler secret put IG_APP_SECRET

npx wrangler deploy
```

배포되면 `https://snsboost-api.<계정>.workers.dev` 주소가 나옵니다. 이 주소를 앱의
**설정 → SNS 자동연동 → 서버 주소**에 넣고 **연결 테스트** → `준비됨` 이면 끝입니다.

## 3. 배포 (대시보드만 — Node 없이 5분)

1. Cloudflare 대시보드 → **Workers & Pages → Create → Worker** → 이름 `snsboost-api`.
2. **Edit code** → `src/worker.js` 내용을 전부 붙여넣기 → **Deploy**.
3. **Settings → Variables and Secrets** 에 아래 4개를 Secret으로 추가
   (Threads App ID/Secret, Instagram App ID/Secret).
4. **Settings → Bindings → Add → KV Namespace** — Variable name `SB`, 새 네임스페이스 만들기.
5. **Settings → Triggers → Cron Triggers → Add** — `* * * * *` (1분마다).
6. **Settings → Variables → Plaintext** 에 `APP_ORIGIN = https://zin3377.github.io` (CORS 허용 주소).

## 4. Meta 앱 설정에서 꼭 맞춰야 하는 값

| 항목 | 값 |
| --- | --- |
| Threads → OAuth 리디렉션 URI | `https://<서버주소>/auth/threads/callback` |
| Instagram → OAuth 리디렉션 URI | `https://<서버주소>/auth/instagram/callback` |
| Threads 권한(scope) | `threads_basic`, `threads_content_publish` |
| Instagram 권한(scope) | `instagram_business_basic`, `instagram_business_content_publish` |

- Threads는 **앱 심사(advanced access) 전에는 앱에 등록한 테스터 계정으로만** 게시할 수 있습니다.
- Instagram은 **프로페셔널(비즈니스/크리에이터) 계정**이어야 하고, 심사 전에는 앱에 초대한 계정만 됩니다.
- 심사 전 테스트는 앱의 **직접 토큰으로 바로 쓰기** 칸(Threads/Instagram 토큰 + 사용자 ID)으로도 가능합니다.

## 5. API

| 메서드 · 경로 | 하는 일 |
| --- | --- |
| `GET /health` | 상태 · Meta 키 설정 여부(`providers`) |
| `GET /auth/{threads,instagram}/start?return=<앱주소>` | 공식 로그인 창으로 302 (state 10분 보관, 복귀 주소 화이트리스트) |
| `GET /auth/{threads,instagram}/callback` | 코드 → 단기 토큰 → 60일 토큰 → 세션 발급 후 `#sb_link=…`로 앱 복귀 |
| `GET /api/session` | 연결된 계정(아이디·만료일) — 토큰은 절대 반환하지 않음 |
| `POST /api/unlink` `{provider}` | 연결 해제(서버에서 토큰 삭제) |
| `POST /api/accounts` | 토큰 유효성 확인(직접 토큰 모드) |
| `POST /api/media` `{data:"data:image/png;base64,…"}` | 카드 이미지 저장 → `{url}` (Meta가 읽어갈 공개 주소) |
| `GET /media/{id}.png` | 저장한 이미지 (immutable 캐시, CORS `*`) |
| `POST /api/publish` | 즉시 발행 — `targets`, `text`, `image_url`, `session` 또는 `tokens` |
| `POST /api/schedule` | 예약 등록 — `when`(ISO 또는 epoch ms), `repeat_days`(0~30) |
| `GET /api/schedule` | 내 예약 목록 |
| `DELETE /api/schedule/{id}` | 예약 취소(세션 또는 발급된 `manage_key`) |
| Cron `* * * * *` | 시각이 된 예약 발행(회차당 4건) + 만료 임박 토큰(7일 이내) 자동 갱신 |

세션 토큰은 `sb_` + 48자리이며, 서버에는 **SHA-256 해시만** 저장합니다. 외부 도메인으로의
OAuth 복귀는 차단(오픈 리다이렉트 방지)되고, CORS는 `APP_ORIGIN`(과 localhost)만 허용합니다.

## 6. 저장 구조 (KV `SB`)

```
state:{state}    OAuth CSRF state (10분)
sess:{sha256}    세션 — 연결 계정별 access_token · user_id · expires_at
sched:{id}       예약 — when · targets · text · image_url · status · repeat_days
owner:{owner}    예약 인덱스
media:{id}       카드 이미지(base64) — R2 바인딩 MEDIA가 있으면 R2 사용
```

## 7. 테스트

```bash
npm test                                   # Node 20+ : node --test (34 tests)
python3 test/run-browser-tests.py          # Node 없이 Chromium으로 같은 테스트
# 또는 브라우저에서 test/browser.html 열기
```

Meta API는 전부 mock이라 실제 게시글은 올라가지 않습니다.

## 8. 알아 둘 것

- 무료 플랜은 요청당 subrequest 수 제한이 있어 예약은 **1회 크론에 4건까지** 처리합니다(1분마다 도니 충분).
- Threads 텍스트는 500자, Instagram 캡션은 2200자로 잘라 보냅니다.
- Instagram은 **JPEG/PNG 공개 URL이 필수**라, 카드 이미지가 없으면 Instagram만 건너뜁니다.
- KV는 결과적 일관성(같은 지역은 즉시)이라 예약 등록 직후 목록이 살짝 늦게 보일 수 있습니다.
