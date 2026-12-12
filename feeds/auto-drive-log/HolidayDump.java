import com.formcompany.autodrivelog.core.HolidayCalendar;

import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/**
 * 앱에 내장된 공휴일 달력을 JSON 으로 출력한다(생성 스크립트·CI 전용, 앱에는 포함되지 않는다).
 *
 * <p>공휴일 규칙은 {@code core/HolidayCalendar} 한 곳에만 있으므로, 서버용 피드도 같은 코드에서
 * 뽑아 낸다. 이렇게 해야 앱과 서버의 공휴일 표가 서로 어긋나지 않는다.
 *
 * <p>빌드:
 * <pre>
 * javac -d build/holiday-dump \
 *     app/src/main/java/com/formcompany/autodrivelog/core/Lunisolar.java \
 *     app/src/main/java/com/formcompany/autodrivelog/core/HolidayCalendar.java \
 *     scripts/HolidayDump.java
 * java -cp build/holiday-dump HolidayDump 2025 2035
 * </pre>
 */
public final class HolidayDump {

    /** {@code core.HolidayFeed.SCHEMA_VERSION} 와 같은 값(피드 계약). */
    private static final int SCHEMA_VERSION = 1;

    private static final ZoneId KST = ZoneId.of("Asia/Seoul");

    public static void main(String[] args) {
        int fromYear = args.length > 0 ? Integer.parseInt(args[0]) : LocalDate.now(KST).getYear() - 1;
        int toYear = args.length > 1 ? Integer.parseInt(args[1]) : fromYear + 6;
        if (toYear < fromYear) {
            throw new IllegalArgumentException("끝 연도가 시작 연도보다 빠릅니다");
        }

        StringBuilder json = new StringBuilder(16 * 1024);
        json.append("{\n");
        json.append("  \"version\": ").append(SCHEMA_VERSION).append(",\n");
        json.append("  \"updatedAt\": \"")
                .append(OffsetDateTime.now(KST).withNano(0)
                        .format(DateTimeFormatter.ISO_OFFSET_DATE_TIME))
                .append("\",\n");
        json.append("  \"source\": \"내장 달력(확정 2026~2030 + 규칙 계산)\",\n");
        json.append("  \"years\": [");
        for (int year = fromYear; year <= toYear; year++) {
            if (year > fromYear) {
                json.append(", ");
            }
            json.append(year);
        }
        json.append("],\n");
        json.append("  \"holidays\": [\n");

        List<String> rows = new ArrayList<>();
        for (int year = fromYear; year <= toYear; year++) {
            for (Map.Entry<LocalDate, String> entry : HolidayCalendar.holidaysOfYear(year).entrySet()) {
                rows.add("    {\"date\": \"" + entry.getKey() + "\", \"name\": \""
                        + escape(entry.getValue()) + "\", \"type\": \""
                        + typeOf(entry.getValue()) + "\"}");
            }
        }
        json.append(String.join(",\n", rows));
        json.append("\n  ]\n}\n");
        System.out.print(json);
    }

    /** 이름 → 종류. {@code core.HolidayFeed.typeOf} 와 같은 규칙(피드 계약). */
    private static String typeOf(String name) {
        if (name.contains("선거")) {
            return "election";
        }
        if (name.contains("임시공휴일")) {
            return "temporary";
        }
        if (name.contains("대체공휴일")) {
            return "substitute";
        }
        return "official";
    }

    private static String escape(String value) {
        return value.replace("\\", "\\\\").replace("\"", "\\\"");
    }
}
