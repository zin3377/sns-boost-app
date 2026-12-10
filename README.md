# SNS부스트 v3.1 — 웹앱(PWA) + 안드로이드 앱

사진 한 장과 한 줄 메모로 카드뉴스와 스레드 · 인스타그램 · 네이버 플레이스 · 블로그 원고를 만드는
소상공인 SNS 자동홍보 앱입니다. 서버 없이 브라우저 안에서만 동작하고, 입력한 내용은 그 기기의
저장소(localStorage)에만 남습니다.

## 바로 쓰기 (웹앱 · 홈 화면 설치)

1. 안드로이드 폰 Chrome에서 <https://zin3377.github.io/sns-boost-app/> 을 엽니다.
2. 화면 아래 **설치** 버튼(또는 Chrome 오른쪽 위 ⋮ → **앱 설치 / 홈 화면에 추가**)을 누릅니다.
3. 홈 화면에 생긴 **SNS부스트** 아이콘으로 앱처럼 열립니다(주소창 없이 전체 화면).

- 한 번 열어 두면 오프라인에서도 열립니다(Service Worker 캐시).
- 카드 테마(크림 · 화이트 · 다크), 가게 정보, 라이브러리, 예약 목록은 앱을 닫아도 유지됩니다.

## 안드로이드 APK

- 빌드: GitHub Actions → **Actions → Build Android APK → 최신 run → Artifacts → `SNSBoost-v3.0-apk`**
- 릴리스: <https://github.com/zin3377/sns-boost-app/releases/tag/v3.0> (`SNSBoost_v3.0.apk`)
- 설치: APK 파일을 폰으로 옮겨 실행 → "출처를 알 수 없는 앱 설치 허용" 후 설치.

앱은 같은 주소(<https://zin3377.github.io/sns-boost-app/>)를 WebView로 열고, 인터넷이 끊기면
앱에 함께 넣어둔 화면(`android/app/src/main/assets/www`)으로 자동 전환합니다.
사진 · 동영상 첨부(`<input type="file">`), 카메라 촬영, 카드 이미지 저장(다운로드/SNS부스트)을 지원합니다.

## 구성

```
index.html            웹앱 본체 (v3.1 단일 페이지)
manifest.json         PWA 매니페스트 (standalone, 아이콘 192/512/maskable)
sw.js                 Service Worker — 앱 껍데기 오프라인 캐시
icons/                아이콘 (192 · 512 · maskable 512)
samples/              샘플 사진 3장 (따라 하기용)
android/              Android WebView 앱 (Gradle, MainActivity)
.github/workflows/    build-android.yml — APK · AAB 자동 빌드
scripts/              sync-web-to-android.sh — 웹앱 → 앱 assets 복사
```

## 고치기

1. `index.html` 등을 수정합니다.
2. `sh scripts/sync-web-to-android.sh` 로 앱 assets를 맞춥니다.
3. 커밋 · 푸시하면 GitHub Pages는 즉시, APK는 Actions 빌드가 끝난 뒤 갱신됩니다.
   (Service Worker 캐시는 `sw.js`의 `VERSION` 값을 올리면 새로 받습니다.)

## 최근 변경 (v3.1.1 · UX)

- 첫 실행 **10초 내 가게 세팅** — 가게 이름 · 업종/특징 · 영업시간을 바로 저장(건너뛰기 가능). 저장한 이름은 예시 세팅이 덮어쓰지 않습니다.
- 결과 화면 **바로 공유** — 선택한 채널 문구를 복사하고 카드 PNG를 OS 공유 시트(인스타 · 스레드 · 카톡)로 바로 넘깁니다. 공유를 지원하지 않는 브라우저는 카드 PNG 저장 + "문구를 복사했어요" 안내로 대체합니다.
- **해시태그 수집 동의 팝업 제거** — 이 앱은 어떤 데이터도 외부로 보내지 않으므로 첫 실행 동의 창과 설정 항목을 없앴습니다(Gemini 키를 넣은 경우에만 Google 공식 API로 직접 전송).
- 설정 · 결과 화면에 **맞춤 세팅/자동화 제작 의뢰** 카드(크몽 · 숨고 · 스레드 DM) 추가.

## 개인정보

- 이 저장소에는 API 키 · 비밀번호 · 고객 정보가 없습니다.
- 앱은 어떤 입력값도 서버로 보내지 않습니다(외부 요청 없음, 폰트·CDN 미사용).
