#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""공휴일 피드 생성 스크립트의 단위 테스트.

    python3 -m unittest scripts/test_generate_holidays_json.py -v
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import generate_holidays_json as gen  # noqa: E402


def valid_rows():
    return [
        gen.entry("2026-01-01", "신정"),
        gen.entry("2026-02-17", "설날"),
        gen.entry("2026-03-01", "삼일절"),
        gen.entry("2026-05-05", "어린이날"),
        gen.entry("2026-06-03", "전국동시지방선거일"),
        gen.entry("2026-06-06", "현충일"),
        gen.entry("2026-08-15", "광복절"),
        gen.entry("2026-09-25", "추석"),
        gen.entry("2026-10-03", "개천절"),
        gen.entry("2026-10-09", "한글날"),
        gen.entry("2026-12-25", "성탄절"),
    ]


def document(rows=None, years=(2026,)):
    return {
        "version": 1,
        "updatedAt": "2026-12-12T06:00:00+09:00",
        "source": "테스트",
        "years": list(years),
        "holidays": rows if rows is not None else valid_rows(),
    }


class TypeTests(unittest.TestCase):
    def test_classifies_names(self):
        self.assertEqual("election", gen.type_of("전국동시지방선거일"))
        self.assertEqual("temporary", gen.type_of("임시공휴일"))
        self.assertEqual("substitute", gen.type_of("대체공휴일(성탄절)"))
        self.assertEqual("official", gen.type_of("성탄절"))

    def test_entry_uses_given_type(self):
        row = gen.entry("2026-12-31", "특별한 날", "temporary")
        self.assertEqual({"date": "2026-12-31", "name": "특별한 날", "type": "temporary"}, row)


class MergeTests(unittest.TestCase):
    def test_api_overrides_same_date_and_keeps_builtin(self):
        base = document()
        api = {2026: [gen.entry("2026-06-03", "지방선거일"),
                      gen.entry("2026-12-14", "임시공휴일")]}
        merged = gen.merge_documents(base, api, [2026])
        by_date = {row["date"]: row for row in merged["holidays"]}
        self.assertEqual("지방선거일", by_date["2026-06-03"]["name"])  # API 우선
        self.assertEqual("temporary", by_date["2026-12-14"]["type"])   # API 추가
        self.assertIn("2026-12-25", by_date)                            # 내장 유지
        self.assertIn("특일정보", merged["source"])
        gen.validate(merged)

    def test_years_filter_drops_other_years(self):
        base = document(rows=valid_rows() + [gen.entry("2027-01-01", "신정")],
                        years=(2026, 2027))
        merged = gen.merge_documents(base, {}, [2026])
        self.assertTrue(all(row["date"].startswith("2026") for row in merged["holidays"]))
        gen.validate(merged)

    def test_without_api_reports_internal_source(self):
        merged = gen.merge_documents(document(), {}, [2026])
        self.assertIn("내장 달력", merged["source"])
        gen.validate(merged)

    def test_output_is_sorted(self):
        rows = list(reversed(valid_rows()))
        merged = gen.merge_documents(document(rows=rows), {}, [2026])
        dates = [row["date"] for row in merged["holidays"]]
        self.assertEqual(sorted(dates), dates)


class ValidateTests(unittest.TestCase):
    def test_valid_document_passes(self):
        gen.validate(document())

    def test_rejects_wrong_version(self):
        doc = document()
        doc["version"] = 2
        self.assertRaises(gen.FeedError, gen.validate, doc)

    def test_rejects_duplicate_dates(self):
        rows = valid_rows()
        rows.append(gen.entry("2026-12-25", "중복"))
        self.assertRaises(gen.FeedError, gen.validate, document(rows))

    def test_rejects_unsorted(self):
        rows = list(reversed(valid_rows()))
        self.assertRaises(gen.FeedError, gen.validate, document(rows))

    def test_rejects_date_outside_years(self):
        rows = valid_rows()[:-1] + [gen.entry("2028-12-25", "성탄절")]
        self.assertRaises(gen.FeedError, gen.validate, document(rows))

    def test_rejects_bad_date(self):
        rows = valid_rows()[:-1] + [gen.entry("2026-02-30", "없는 날")]
        self.assertRaises(gen.FeedError, gen.validate, document(rows))

    def test_rejects_unknown_type(self):
        rows = valid_rows()[:-1] + [gen.entry("2026-12-31", "이상", "holiday")]
        self.assertRaises(gen.FeedError, gen.validate, document(rows))

    def test_rejects_too_few_entries(self):
        self.assertRaises(gen.FeedError, gen.validate, document(valid_rows()[:5]))

    def test_rejects_naive_timestamp(self):
        doc = document()
        doc["updatedAt"] = "2026-12-12T06:00:00"
        self.assertRaises(gen.FeedError, gen.validate, doc)

    def test_rejects_oversized_payload(self):
        doc = document()
        raw = gen.serialize(doc) + b" " * gen.MAX_BYTES
        self.assertRaises(gen.FeedError, gen.validate, doc, raw)


class KasiParsingTests(unittest.TestCase):
    def test_json_response(self):
        payload = json.dumps({
            "response": {
                "header": {"resultCode": "00", "resultMsg": "NORMAL SERVICE."},
                "body": {"items": {"item": [
                    {"locdate": 20261214, "dateName": "임시공휴일", "isHoliday": "Y"},
                    {"locdate": 20261215, "dateName": "기념일", "isHoliday": "N"},
                ]}},
            }
        }).encode("utf-8")
        rows = gen._kasi_items_from_json(payload)
        self.assertEqual([{"date": "2026-12-14", "name": "임시공휴일", "type": "temporary"}], rows)

    def test_single_item_is_not_a_list(self):
        payload = json.dumps({
            "response": {
                "header": {"resultCode": "00"},
                "body": {"items": {"item":
                    {"locdate": "20260603", "dateName": "전국동시지방선거일", "isHoliday": "Y"}}},
            }
        }).encode("utf-8")
        rows = gen._kasi_items_from_json(payload)
        self.assertEqual("election", rows[0]["type"])

    def test_error_code_raises(self):
        payload = json.dumps({"response": {"header": {"resultCode": "30",
                                                       "resultMsg": "SERVICE KEY IS NOT REGISTERED"}}}).encode()
        self.assertRaises(gen.FeedError, gen._kasi_items_from_json, payload)

    def test_xml_response(self):
        payload = """<?xml version="1.0" encoding="UTF-8"?>
        <response><header><resultCode>00</resultCode><resultMsg>OK</resultMsg></header>
        <body><items>
          <item><locdate>20261214</locdate><dateName>임시공휴일</dateName><isHoliday>Y</isHoliday></item>
          <item><locdate>20261215</locdate><dateName>기념일</dateName><isHoliday>N</isHoliday></item>
        </items></body></response>""".encode("utf-8")
        rows = gen._kasi_items_from_xml(payload)
        self.assertEqual(1, len(rows))
        self.assertEqual("임시공휴일", rows[0]["name"])


class FileTests(unittest.TestCase):
    def test_write_atomic_reports_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "holidays.json"
            self.assertTrue(gen.write_atomic(path, document()))
            self.assertFalse(gen.write_atomic(path, document()))
            loaded = json.loads(path.read_text(encoding="utf-8"))
            gen.validate(loaded)
            self.assertEqual(len(valid_rows()), len(loaded["holidays"]))

    def test_committed_base_matches_app_calendar(self):
        """기준 데이터가 앱 달력과 어긋나면(공휴일 규칙 변경) 여기서 먼저 깨진다."""
        if not gen.DEFAULT_BASE.exists():
            self.skipTest("기준 데이터 파일이 없는 저장소입니다(배포 전용)")
        if not (gen.shutil.which("javac") and gen.shutil.which("java")):
            self.skipTest("JDK 가 없어 앱 달력을 뽑을 수 없습니다")
        if not all(path.exists() for path in gen.JAVA_SOURCES):
            self.skipTest("앱 소스가 없는 저장소입니다(배포용 저장소)")
        current = gen.dump_builtin(2025, 2040)
        committed = json.loads(gen.DEFAULT_BASE.read_text(encoding="utf-8"))
        now = {row["date"]: row["name"] for row in current["holidays"]}
        saved = {row["date"]: row["name"] for row in committed["holidays"]}
        self.assertEqual(sorted(now), sorted(saved),
                         "기준 데이터의 날짜 집합이 앱 달력과 다릅니다. --refresh-base --save-base 로 갱신하세요.")
        different = sorted(date for date in now if now[date] != saved[date])
        self.assertFalse(different, f"기준 데이터의 이름이 앱 달력과 다릅니다: {different[:5]}")

    def test_committed_base_is_valid_after_merge(self):
        base_path = gen.DEFAULT_BASE
        if not base_path.exists():
            self.skipTest("기준 데이터 파일이 없는 저장소입니다(배포 전용)")
        base = json.loads(base_path.read_text(encoding="utf-8"))
        years = sorted({int(row["date"][:4]) for row in base["holidays"]})
        self.assertGreaterEqual(len(years), 5)
        merged = gen.merge_documents(base, {}, years)
        gen.validate(merged)
        # 앱의 확정 표와 같은 이름이 유지되는지(샘플)
        by_date = {row["date"]: row["name"] for row in merged["holidays"]}
        self.assertEqual("전국동시지방선거일", by_date["2026-06-03"])
        self.assertEqual("설날", by_date["2026-02-17"])


if __name__ == "__main__":
    unittest.main()
