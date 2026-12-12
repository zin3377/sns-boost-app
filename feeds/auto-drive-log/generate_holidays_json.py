#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""공휴일 피드(holidays.json) 생성·검증 스크립트.

앱(안드로이드)은 공개 정적 URL에서 이 파일을 하루 한 번 내려받아 임시공휴일·선거일을 반영한다.
이 스크립트는 그 파일을 만들고, 만들어진 파일이 앱의 계약(스키마)을 지키는지 검사한다.

기준 데이터는 앱의 내장 달력(`core/HolidayCalendar`)에서 그대로 뽑아 쓴다. 그래야 앱과 서버의
공휴일 표가 서로 어긋나지 않는다. 여기에 공공데이터포털의 한국천문연구원 특일정보 API를
환경변수 `DATA_GO_KR_SERVICE_KEY` 가 있을 때만 덧붙인다. 키가 없어도 내장 달력만으로
유효한 피드를 만들 수 있다.

사용 예:
    # 앱에 넣는 초기 피드 생성(키 없이, 내장 달력 기준)
    python3 scripts/generate_holidays_json.py --out app/src/main/assets/holidays.json

    # 배포용 피드 생성(특일정보 API 병합)
    DATA_GO_KR_SERVICE_KEY=... python3 scripts/generate_holidays_json.py --out holidays.json

    # 만들어진 파일 검증
    python3 scripts/generate_holidays_json.py --check holidays.json

    # 내장 달력에서 기준 데이터(scripts/data/base_holidays.json)를 다시 뽑기
    python3 scripts/generate_holidays_json.py --refresh-base --save-base

검증 규칙(앱의 `core/HolidayFeed` 와 동일):
  * version 은 1
  * updatedAt 은 시간대가 있는 ISO-8601
  * holidays 항목: date(YYYY-MM-DD), name(1~60자), type(official|substitute|election|temporary)
  * 날짜 중복 없음, years 에 선언한 연도만, 전체 10~5000건, 파일 1MiB 이하
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote
from xml.etree import ElementTree

KST = timezone(timedelta(hours=9))
SCHEMA_VERSION = 1
MAX_BYTES = 1024 * 1024
MAX_ENTRIES = 5000
MIN_ENTRIES = 10
ALLOWED_TYPES = ("official", "substitute", "election", "temporary")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MIN_YEAR, MAX_YEAR = 1990, 2100

KASI_URL = "https://apis.data.go.kr/B090041/openapi/service/SpcdeInfoService/getRestDeInfo"
USER_AGENT = "AutoDriveLog-feed/1.0"

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_BASE = ROOT / "scripts" / "data" / "base_holidays.json"

JAVA_SOURCES = [
    ROOT / "app" / "src" / "main" / "java" / "com" / "formcompany" / "autodrivelog" / "core" / "Lunisolar.java",
    ROOT / "app" / "src" / "main" / "java" / "com" / "formcompany" / "autodrivelog" / "core" / "HolidayCalendar.java",
    ROOT / "scripts" / "HolidayDump.java",
]


class FeedError(Exception):
    """피드가 계약을 어겼을 때."""


# ── 공통 ────────────────────────────────────────────────────────

def now_kst() -> str:
    return datetime.now(KST).replace(microsecond=0).isoformat()


def type_of(name: str) -> str:
    if "선거" in name:
        return "election"
    if "임시공휴일" in name:
        return "temporary"
    if "대체공휴일" in name:
        return "substitute"
    return "official"


def entry(date: str, name: str, kind: str | None = None) -> dict:
    return {"date": date, "name": name.strip(), "type": kind or type_of(name)}


# ── 기준 데이터: 앱 내장 달력 ───────────────────────────────────

def dump_builtin(from_year: int, to_year: int) -> dict:
    """앱의 `HolidayCalendar` 를 javac/java 로 실행해 JSON 을 받는다."""
    javac = shutil.which("javac")
    java = shutil.which("java")
    if javac is None or java is None:
        java_home = os.environ.get("JAVA_HOME")
        if java_home:
            javac = javac or str(Path(java_home) / "bin" / "javac")
            java = java or str(Path(java_home) / "bin" / "java")
    if not javac or not java or not Path(javac).exists() or not Path(java).exists():
        raise FeedError(
            "JDK(javac/java)를 찾을 수 없습니다. 내장 달력에서 기준 데이터를 뽑으려면 JDK 17 이 필요합니다. "
            "이미 만들어진 기준 데이터를 쓰려면 --base 경로를 지정하세요."
        )

    with tempfile.TemporaryDirectory(prefix="holiday-dump-") as tmp:
        subprocess.run(
            [javac, "-encoding", "UTF-8", "-d", tmp] + [str(path) for path in JAVA_SOURCES],
            check=True,
            capture_output=True,
        )
        completed = subprocess.run(
            [java, "-Dfile.encoding=UTF-8", "-cp", tmp, "HolidayDump", str(from_year), str(to_year)],
            check=True,
            capture_output=True,
        )
    return json.loads(completed.stdout.decode("utf-8"))


# ── 선택: 한국천문연구원 특일정보 API ───────────────────────────

def _kasi_query(service_key: str, year: int) -> str:
    key = service_key if "%" in service_key else quote(service_key, safe="")
    return (
        f"{KASI_URL}?serviceKey={key}&solYear={year}&numOfRows=100&pageNo=1&_type=json"
    )


def _kasi_items_from_json(payload: bytes) -> list[dict]:
    data = json.loads(payload.decode("utf-8"))
    response = data.get("response", {})
    header = response.get("header", {})
    code = str(header.get("resultCode", ""))
    if code not in ("00", "0"):
        raise FeedError(f"특일정보 API 오류: {header.get('resultMsg', code)}")
    body = response.get("body", {})
    items = body.get("items", {})
    item = items.get("item", []) if isinstance(items, dict) else []
    if isinstance(item, dict):
        item = [item]
    out = []
    for row in item:
        if str(row.get("isHoliday", "Y")).upper() != "Y":
            continue
        locdate = str(row.get("locdate", "")).strip()
        name = str(row.get("dateName", "")).strip()
        if len(locdate) != 8 or not locdate.isdigit() or not name:
            continue
        date = f"{locdate[0:4]}-{locdate[4:6]}-{locdate[6:8]}"
        out.append(entry(date, name))
    return out


def _kasi_items_from_xml(payload: bytes) -> list[dict]:
    root = ElementTree.fromstring(payload)
    code = (root.findtext(".//resultCode") or "").strip()
    if code not in ("00", "0"):
        raise FeedError(f"특일정보 API 오류: {(root.findtext('.//resultMsg') or code).strip()}")
    out = []
    for item in root.iter("item"):
        if (item.findtext("isHoliday") or "Y").strip().upper() != "Y":
            continue
        locdate = (item.findtext("locdate") or "").strip()
        name = (item.findtext("dateName") or "").strip()
        if len(locdate) != 8 or not locdate.isdigit() or not name:
            continue
        out.append(entry(f"{locdate[0:4]}-{locdate[4:6]}-{locdate[6:8]}", name))
    return out


def fetch_kasi(service_key: str, year: int, timeout: int = 15) -> list[dict]:
    request = urllib.request.Request(
        _kasi_query(service_key, year),
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = response.read(MAX_BYTES + 1)
    if len(payload) > MAX_BYTES:
        raise FeedError("특일정보 응답이 너무 큽니다")
    if payload.lstrip().startswith(b"{"):
        return _kasi_items_from_json(payload)
    return _kasi_items_from_xml(payload)


# ── 병합·검증 ──────────────────────────────────────────────────

def merge_documents(base: dict, api_by_year: dict[int, list[dict]], years: list[int]) -> dict:
    """내장 달력 기준 데이터 위에 API 결과를 덮어쓴다(같은 날짜는 API 이름이 우선)."""
    merged: dict[str, dict] = {}
    wanted = set(years)
    for row in base.get("holidays", []):
        date = row.get("date", "")
        if date[:4].isdigit() and int(date[:4]) in wanted:
            merged[date] = entry(date, str(row.get("name", "")), row.get("type"))
    api_years = sorted(api_by_year)
    for year in api_years:
        if year not in wanted:
            continue
        for row in api_by_year[year]:
            merged[row["date"]] = row

    if api_years:
        source = "한국천문연구원 특일정보 + 내장 달력"
    else:
        source = "내장 달력(확정 2026~2030 + 규칙 계산)"

    return {
        "version": SCHEMA_VERSION,
        "updatedAt": now_kst(),
        "source": source,
        "years": years,
        "holidays": [merged[date] for date in sorted(merged)],
    }


def validate(doc: dict, raw: bytes | None = None) -> None:
    if not isinstance(doc, dict):
        raise FeedError("최상위가 객체가 아닙니다")
    if doc.get("version") != SCHEMA_VERSION:
        raise FeedError(f"version 은 {SCHEMA_VERSION} 이어야 합니다")
    updated = doc.get("updatedAt")
    if not isinstance(updated, str):
        raise FeedError("updatedAt 이 없습니다")
    try:
        parsed = datetime.fromisoformat(updated.replace("Z", "+00:00"))
    except ValueError as error:
        raise FeedError(f"updatedAt 형식이 올바르지 않습니다: {updated}") from error
    if parsed.tzinfo is None:
        raise FeedError("updatedAt 에 시간대가 없습니다")

    years = doc.get("years")
    if not isinstance(years, list) or not years:
        raise FeedError("years 가 비어 있습니다")
    clean_years = []
    for year in years:
        if not isinstance(year, int) or not (MIN_YEAR <= year <= MAX_YEAR):
            raise FeedError(f"years 값이 올바르지 않습니다: {year!r}")
        clean_years.append(year)
    if len(set(clean_years)) != len(clean_years):
        raise FeedError("years 에 중복된 연도가 있습니다")
    if clean_years != sorted(clean_years):
        raise FeedError("years 는 오름차순이어야 합니다")
    year_set = set(clean_years)

    holidays = doc.get("holidays")
    if not isinstance(holidays, list):
        raise FeedError("holidays 목록이 없습니다")
    if not (MIN_ENTRIES <= len(holidays) <= MAX_ENTRIES):
        raise FeedError(f"holidays 항목 수가 범위를 벗어났습니다: {len(holidays)}")

    seen = set()
    last_date = ""
    for index, row in enumerate(holidays):
        if not isinstance(row, dict):
            raise FeedError(f"holidays[{index}] 가 객체가 아닙니다")
        date = row.get("date")
        name = row.get("name")
        kind = row.get("type")
        if not isinstance(date, str) or not DATE_RE.match(date):
            raise FeedError(f"holidays[{index}] 날짜 형식 오류: {date!r}")
        try:
            datetime.strptime(date, "%Y-%m-%d")
        except ValueError as error:
            raise FeedError(f"holidays[{index}] 날짜가 실제로 없습니다: {date}") from error
        if int(date[:4]) not in year_set:
            raise FeedError(f"holidays[{index}] 연도가 years 에 없습니다: {date}")
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 60:
            raise FeedError(f"holidays[{index}] 이름이 올바르지 않습니다")
        if kind not in ALLOWED_TYPES:
            raise FeedError(f"holidays[{index}] 종류가 올바르지 않습니다: {kind!r}")
        if date in seen:
            raise FeedError(f"날짜가 중복되었습니다: {date}")
        if date < last_date:
            raise FeedError("holidays 는 날짜 오름차순이어야 합니다")
        seen.add(date)
        last_date = date

    payload = raw if raw is not None else serialize(doc)
    if len(payload) > MAX_BYTES:
        raise FeedError(f"피드가 너무 큽니다: {len(payload)} bytes")


def serialize(doc: dict) -> bytes:
    return (json.dumps(doc, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def write_atomic(path: Path, doc: dict) -> bool:
    """파일을 원자적으로 쓴다. 내용이 같으면 쓰지 않고 False."""
    payload = serialize(doc)
    validate(doc, payload)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_bytes() == payload:
        return False
    with tempfile.NamedTemporaryFile("wb", dir=path.parent, delete=False, prefix=path.name,
                                     suffix=".tmp") as handle:
        handle.write(payload)
        temporary = Path(handle.name)
    os.replace(temporary, path)
    return True


# ── 실행 ────────────────────────────────────────────────────────

def default_years() -> list[int]:
    first = datetime.now(KST).year - 1
    return list(range(first, first + 7))


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="공휴일 피드(holidays.json) 생성·검증")
    parser.add_argument("--out", type=Path, help="생성할 파일 경로")
    parser.add_argument("--check", type=Path, help="이미 만든 파일을 검증")
    parser.add_argument("--base", type=Path, default=DEFAULT_BASE, help="기준 데이터 파일")
    parser.add_argument("--refresh-base", action="store_true",
                        help="내장 달력(Java)에서 기준 데이터를 다시 뽑는다")
    parser.add_argument("--save-base", action="store_true",
                        help="새로 뽑은 기준 데이터를 --base 경로에 저장")
    parser.add_argument("--from-year", type=int)
    parser.add_argument("--to-year", type=int)
    parser.add_argument("--no-api", action="store_true", help="API 키가 있어도 쓰지 않는다")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)

    if args.check:
        raw = args.check.read_bytes()
        if len(raw) > MAX_BYTES:
            raise FeedError("피드가 너무 큽니다")
        doc = json.loads(raw.decode("utf-8"))
        validate(doc, raw)
        if not args.quiet:
            print(f"OK {args.check} · {len(doc['holidays'])}건 · years {doc['years'][0]}~{doc['years'][-1]}")
        return 0

    if not args.out:
        parser.error("--out 또는 --check 가 필요합니다")

    if args.from_year and args.to_year:
        if args.to_year < args.from_year:
            parser.error("--to-year 가 --from-year 보다 빠릅니다")
        years = list(range(args.from_year, args.to_year + 1))
    else:
        years = default_years()

    base_path: Path = args.base
    if args.refresh_base or not base_path.exists():
        dump_from = min(years[0], datetime.now(KST).year - 1)
        dump_to = max(years[-1], datetime.now(KST).year + 14)
        base = dump_builtin(dump_from, dump_to)
        if args.save_base or not base_path.exists():
            base_path.parent.mkdir(parents=True, exist_ok=True)
            base_path.write_bytes(serialize(base))
    else:
        base = json.loads(base_path.read_text(encoding="utf-8"))
    base_years = sorted({
        int(row["date"][:4]) for row in base.get("holidays", [])
        if isinstance(row, dict) and DATE_RE.match(str(row.get("date", "")))
    })
    if not base_years:
        raise FeedError("기준 데이터에 공휴일이 없습니다. --refresh-base 로 다시 만들어 주세요.")

    api_by_year: dict[int, list[dict]] = {}
    service_key = os.environ.get("DATA_GO_KR_SERVICE_KEY", "").strip()
    if service_key and not args.no_api:
        for year in years:
            try:
                items = fetch_kasi(service_key, year)
            except Exception as error:  # API 장애가 피드 생성을 막지 않게 한다.
                print(f"WARN {year}년 특일정보를 받지 못했습니다: {error}", file=sys.stderr)
                continue
            if items:
                api_by_year[year] = items
    elif not args.quiet:
        print("INFO DATA_GO_KR_SERVICE_KEY 가 없어 내장 달력만으로 생성합니다.")

    document = merge_documents(base, api_by_year, years)
    validate(document)
    changed = write_atomic(args.out, document)
    if not args.quiet:
        extra = sum(1 for row in document["holidays"]
                    if row["type"] in ("election", "temporary"))
        print(f"{'갱신' if changed else '변경 없음'} {args.out} · {len(document['holidays'])}건"
              f" · years {years[0]}~{years[-1]} · election/temporary {extra}건"
              f" · {len(serialize(document))} bytes")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except FeedError as error:
        print(f"ERROR {error}", file=sys.stderr)
        sys.exit(1)
