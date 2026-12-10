# SNS부스트 v3.2.4 — 웹앱(PWA) + 안드로이드 앱 + 자동발행 서버

사진 한 장과 한 줄 메모로 카드뉴스와 스레드 · 인스타그램 · 네이버 플레이스 · 블로그 원고를 만들고,
**계정을 연결하면 예약한 시간에 실제로 발행**되는 소상공인 SNS 자동홍보 앱입니다.

- 웹앱: <https://zin3377.github.io/sns-boost-app/>
- 자동발행 서버: `server/` (Cloudflare Worker — 아래 "자동발행 서버" 참고)

## 바로 쓰기 (웹앱 · 홈 화면 설치)

1. 안드로이드 폰 Chrome에서 <https://zin3377.github.io/sns-boost-app/> 을 엽니다.
2. 화면 아래 **설치** 버튼(또는 Chrome 오른쪽 위 ⋮ → **앱 설치 / 홈 화면에 추가**)을 누릅니다.
3. 홈 화면에 생긴 **SNS부스트** 아이콘으로 앱처럼 열립니다(주소창 없이 전체 화면).

- 한 번 열어 두면 오프라인에서도 열립니다(Service Worker 캐시).
- 카드 테마(크림 · 화이트 · 다크), 가게 정보, 라이브러리, 예약 목록은 앱을 닫아도 유지됩니다.

## 자동발행 (Threads · Instagram) — v3.2

**설정 → G. SNS 자동연동**에서 두 단계만 하면 됩니다.

1. **자동발행 서버 주소** 저장 → `연결 테스트`(상태 배지 `준비됨`)
2. **Threads 계정 연결 / Instagram 계정 연결** → Meta 공식 로그인 창에서 허용

- 로그인은 Meta의 **공식 로그인 창(OAuth)** 에서 이루어집니다. **아이디·비밀번호는 앱도 서버도 저장하지
  않으며**, 서버에는 게시 권한 토큰만 남습니다(60일마다 자동 갱신). `연결 해제`를 누르면 서버에서 즉시 삭제됩니다.
- 연결 후 결과 화면의 **OK 바로 발행**이 실제 게시로 이어지고, **오토파일럿으로 이번 주 채우기**는
  서버에 예약을 등록해 **앱을 꺼 두어도** 그 시각에 자동 발행합니다.
- 서버를 쓰지 않을 때는 기존처럼 **바로 공유**(문구 복사 + 카드 공유 시트)로 씁니다.
- Meta 앱 심사 전에도 **직접 토큰으로 바로 쓰기** 칸에 본인 토큰을 넣어 실제 발행을 시험할 수 있습니다.

서버 설치·Meta 앱 발급은 [`../documents/SNS부스트_자동연동_서버_세팅_가이드.md`] 를 보세요
(저장소 밖 문서라면 `server/README.md`만으로도 배포할 수 있습니다).

## 안드로이드 APK

- 빌드: GitHub Actions → **Actions → Build Android APK → 최신 run → Artifacts → `SNSBoost-v3.0-apk`**
- 릴리스: <https://github.com/zin3377/sns-boost-app/releases/tag/v3.0> (`SNSBoost_v3.0.apk`)
- 설치: APK 파일을 폰으로 옮겨 실행 → "출처를 알 수 없는 앱 설치 허용" 후 설치.

앱은 같은 주소(<https://zin3377.github.io/sns-boost-app/>)를 WebView로 열고, 인터넷이 끊기면
앱에 함께 넣어둔 화면(`android/app/src/main/assets/www`)으로 자동 전환합니다.
사진 · 동영상 첨부(`<input type="file">`), 카메라 촬영, 카드 이미지 저장(다운로드/SNS부스트)을 지원합니다.

## 구성

```
index.html            웹앱 본체 (v3.2 단일 페이지)
manifest.json         PWA 매니페스트 (standalone, 아이콘 192/512/maskable)
sw.js                 Service Worker — 앱 껍데기 오프라인 캐시 (snsboost-v3.2.4)
icons/                아이콘 (192 · 512 · maskable 512)
samples/              샘플 사진 3장 (따라 하기용)
android/              Android WebView 앱 (Gradle, MainActivity)
server/               자동발행 서버 (Cloudflare Worker · OAuth · 예약 Cron · 테스트)
.github/workflows/    build-android.yml — APK · AAB 자동 빌드
scripts/              sync-web-to-android.sh — 웹앱 → 앱 assets 복사
```

## 자동발행 서버 (server/)

```
server/src/worker.js        단일 파일 Worker — OAuth · 미디어 · 발행 · 예약 · Cron
server/wrangler.toml        KV · Cron · 환경변수 설정
server/package.json         npm run dev / deploy / test
server/test/worker.test.*   단위 테스트 34건 (node --test, 또는 test/browser.html)
```

- 배포: `cd server && npx wrangler secret put THREADS_APP_ID … && npx wrangler deploy`
  (Node 없이 Cloudflare 대시보드에 붙여넣어도 됩니다 — 가이드 참고)
- 무료 플랜으로 24시간 가동 + **1분마다 Cron**이 예약 발행을 처리합니다.
- `npm test` = `node --test test/worker.test.mjs` (34 tests). Node가 없으면
  `server/test/browser.html` 을 브라우저에서 열면 같은 테스트가 그대로 돌아갑니다.

## 고치기

1. `index.html` 등을 수정합니다.
2. `sh scripts/sync-web-to-android.sh` 로 앱 assets를 맞춥니다.
3. 커밋 · 푸시하면 GitHub Pages는 즉시, APK는 Actions 빌드가 끝난 뒤 갱신됩니다.
   (Service Worker 캐시는 `sw.js`의 `VERSION` 값을 올리면 새로 받습니다.)

## 최근 변경 (v3.2.4 · 무료 AI 키 안내 · 버전 표기 정리)

- **설정 → B. AI 엔진 · Gemini** 키 입력칸 위에 **접이식 '무료 AI 키 1분 발급 안내'** 를 넣었습니다.
  평소에는 `✨ 무료 AI 키 1분 발급 안내 · 1분 ▾` 한 줄로 접혀 있고, 누르면 ① 무료 키 받기(구글 로그인)
  → ② API 키 만들기·`AIza…` 복사 → ③ 아래 칸에 붙여넣고 저장(무료 · 내 폰에만 저장) 3단계와
  `무료 키 받기 ↗`(aistudio.google.com/apikey) 버튼이 펼쳐집니다. 키를 저장하면 배지가 **연결됨**으로 바뀝니다.
- 스튜디오 화면은 그대로 두었습니다(안내 카드 없음).
- **버전 표기 통일** — 상단 헤더 배지·설명서·"이 앱에 대해"·매니페스트를 **v3.2.4**로 맞췄습니다
  (`sw.js` `snsboost-v3.2.4`).

## 최근 변경 (v3.2.3 · 사진 편집기 + 핵심 키워드)

- **원터치 사진 편집기** — 스튜디오 2단계 사진 썸네일의 연필 버튼으로 열립니다.
  90° 회전 · 1:1/4:5 비율 · 확대 · 위치 드래그 · 밝기 · 색감 4종(원본·화사하게·음식 따뜻하게·카페 감성),
  홍보 스티커 10종(NEW·1+1·오늘만·추천·인기·품절임박·🔥·✨·☕·❤️), 사진 위 글쓰기(글자색 4종·배경 박스·크기).
  `편집 완료`를 누르면 합성된 사진으로 슬롯이 바뀌고 카드뉴스 10종·바로 공유에 그대로 반영됩니다. `원본`으로 되돌리기.
- **핵심 키워드 · 꼭 넣을 문장(선택)** — 스튜디오 메모 바로 아래 접이식 카드(설정 A 매장 정보와 동기화).
  입력한 문장은 **다섯 채널 본문 모두**에 들어가고, 빠졌으면 생성 뒤 자동으로 보강합니다(AI 사용 시 프롬프트 포함).

## 최근 변경 (v3.2 · 자동연동)

- **SNS 자동연동** 설정 섹션 — 서버 주소 · 연결 테스트 · Threads/Instagram OAuth 원클릭 연결 · 연결 해제,
  직접 토큰(테스트용) 입력, 만료일 표시.
- **OK 바로 발행** — 연결된 계정으로 카드 이미지 + 문구를 실제 발행하고, 채널별 결과(성공/실패·게시물 보기)를 보여 줍니다.
- **오토파일럿 서버 예약** — 이번 주 예약을 서버에 등록해 앱을 꺼도 발행. 캘린더에 `서버 예약` 표시, 취소하면 서버 예약도 취소.
- **보안 안내** — 설정과 설명서(④ 연결 탭)에 "아이디·비밀번호는 저장되지 않아요"(Meta 공식 로그인 · 게시 권한 토큰만) 명시.
- 헤더 배지가 연결 상태에 따라 `시연 모드 ↔ 자동발행 ON` 으로 바뀝니다.

## 개인정보

- 이 저장소에는 API 키 · 비밀번호 · 고객 정보가 없습니다.
- 서버를 연결하지 않으면 앱은 어떤 입력값도 외부로 보내지 않습니다(폰트·CDN 미사용).
- 서버를 연결하면 **발행에 필요한 문구·카드 이미지와 게시 권한 토큰만** 대표님이 세운 서버로 갑니다.
