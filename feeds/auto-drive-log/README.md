# 공휴일 피드 (자동 운행일지)

안드로이드 앱 **자동 운행일지**가 임시공휴일·선거일을 반영할 때 내려받는 공개 데이터입니다.
개인정보는 담지 않으며, 공개된 공휴일 정보만 게시합니다.

- 배포 주소: <https://zin3377.github.io/sns-boost-app/feeds/auto-drive-log/holidays.json>
- 갱신: 매일 06:00 KST (`.github/workflows/update-holidays-feed.yml`)
- 형식:

```json
{
  "version": 1,
  "updatedAt": "2026-12-12T06:00:00+09:00",
  "source": "한국천문연구원 특일정보 + 내장 달력",
  "years": [2025, 2026, 2027],
  "holidays": [
    {"date": "2026-06-03", "name": "전국동시지방선거일", "type": "election"}
  ]
}
```

`type` 은 `official`(법정 공휴일) · `substitute`(대체공휴일) · `election`(선거일) ·
`temporary`(임시공휴일) 중 하나입니다.

## 만드는 방법

```bash
DATA_GO_KR_SERVICE_KEY=... python3 feeds/auto-drive-log/generate_holidays_json.py \
  --base feeds/auto-drive-log/base_holidays.json \
  --out feeds/auto-drive-log/holidays.json
python3 feeds/auto-drive-log/generate_holidays_json.py --check feeds/auto-drive-log/holidays.json
```

- `base_holidays.json` 은 앱의 내장 달력(`core/HolidayCalendar`)에서 뽑은 기준 데이터입니다.
  앱의 공휴일 규칙이 바뀌면 앱 저장소에서 `--refresh-base --save-base` 로 다시 뽑아 이 파일을 갱신합니다.
- `DATA_GO_KR_SERVICE_KEY` 가 있으면 한국천문연구원 특일정보 API 결과를 합치고, 없으면 기준 데이터만으로
  생성합니다(파이프라인은 멈추지 않음).
- 결과는 앱과 같은 스키마 검증을 통과해야 커밋됩니다. 검증에 실패하면 배포하지 않습니다.

## 앱 쪽 동작

앱은 하루 한 번(24시간) 이 주소를 확인하고, 받은 내용이 형식을 통과할 때만 반영합니다.
인터넷이 없거나 응답이 깨져 있으면 앱에 저장된 달력과 내장 달력으로 그대로 동작합니다.
