package xyz.hunaochufang.awesomeinterview;

import org.json.JSONObject;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.time.OffsetDateTime;
import java.time.ZoneId;
import java.time.ZonedDateTime;

/** Host test with the Android org.json implementation and the shared NLP corpus. */
public final class LocalEventParserTest {
    private static final ZoneId ZONE = ZoneId.of("Asia/Shanghai");

    private static JSONObject parse(String text, ZonedDateTime now) throws Exception {
        return LocalEventParser.parse(text, now, "09:30", "17:00");
    }

    private static boolean same(JSONObject a, String key, JSONObject b, String other) throws Exception {
        return OffsetDateTime.parse(a.getString(key)).isEqual(OffsetDateTime.parse(b.getString(other)));
    }

    public static void main(String[] args) throws Exception {
        int failures = 0, count = 0;
        for (String line : Files.readAllLines(Paths.get("tests/fixtures/schedule_nlp_benchmark.jsonl"))) {
            JSONObject test = new JSONObject(line);
            String text = test.getString("text");
            boolean valid = test.getString("status").equals("success");
            count++;
            try {
                JSONObject actual = parse(text, OffsetDateTime.parse(test.getString("reference_time")).atZoneSameInstant(ZONE));
                JSONObject expected = test.optJSONObject("data");
                if (valid && same(actual, "start_at", expected, "start_time") && same(actual, "end_at", expected, "end_time")
                        && actual.getString("title").equals(expected.getString("title"))
                        && actual.getBoolean("all_day") == expected.getBoolean("all_day")
                        && actual.getString("location_text").equals(expected.isNull("location") ? "" : expected.getString("location"))) continue;
                System.err.println(text + ": " + actual);
            } catch (IllegalArgumentException error) {
                if (!valid) continue;
                System.err.println(text + ": " + error);
            }
            failures++;
        }
        if (failures != 0) throw new AssertionError(failures + " mismatches");
        ZonedDateTime now = ZonedDateTime.of(2026,12,2,10,30,0,0,ZONE);
        for (String phrase : new String[]{"明后天","明天后天","这两天","这周"}) {
            String title = "看一下额度能不能上调一点";
            JSONObject draft = parse(phrase + title, now);
            int first = phrase.startsWith("明") ? 3 : 2;
            int last = phrase.equals("这周") ? 6 : first + 1;
            if (!title.equals(draft.getString("title"))
                    || !draft.getString("start_at").equals("2026-12-0" + first + "T09:30+08:00")
                    || !draft.getString("end_at").equals("2026-12-0" + last + "T17:00+08:00")) throw new AssertionError(draft);
        }
        if (!parse("明天下午三点开会", now).getJSONArray("reminder_offsets_minutes").toString().equals("[0]"))
            throw new AssertionError("Default reminder");
        if (parse("明天下午三点开会不用提醒", now).getJSONArray("reminder_offsets_minutes").length() != 0)
            throw new AssertionError("Explicitly disabled reminder");
        JSONObject interview = parse("明天下午三点和字节面试，地点望京，提前半小时提醒", now);
        if (!interview.getString("event_type").equals("interview") || !interview.getString("location_text").equals("望京")
                || interview.getJSONArray("reminder_offsets_minutes").getInt(0) != 30) throw new AssertionError(interview);
        for (String sample : new String[]{"下周末下午三点开会", "明天14:开会", "明天9:70开会"}) {
            try {
                parse(sample, now);
                throw new AssertionError(sample);
            } catch (IllegalArgumentException expected) {
                // Require clarification instead of guessing.
            }
        }
        JSONObject week = parse("这周每天都使用claude润色开题报告", now);
        if (!week.getBoolean("all_day") || !week.getString("title").equals("使用claude润色开题报告")
                || !week.getString("start_at").startsWith("2026-11-30T00:00")
                || !week.getString("end_at").startsWith("2026-12-07T00:00")) throw new AssertionError(week);
        JSONObject hours = parse("这周每天19点到20点开会", now);
        if (!hours.getString("start_at").startsWith("2026-11-30T19:00")
                || !hours.getString("end_at").startsWith("2026-12-06T20:00")) throw new AssertionError(hours);
        if (!parse("明天下午三点开会两小时", now).getString("end_at").startsWith("2026-12-03T17:00"))
            throw new AssertionError("duration");
        if (!parse("下周三上午十点开会到十一点", now).getString("title").equals("开会"))
            throw new AssertionError("title between clocks");
        for (String input : new String[]{"今晚十一点到明天凌晨一点开会", "明晚十一点到次日凌晨一点开会"}) {
            JSONObject overnight = parse(input, now);
            int day = input.startsWith("今") ? 2 : 3;
            if (!overnight.getString("start_at").startsWith("2026-12-0" + day + "T23:00")
                    || !overnight.getString("end_at").startsWith("2026-12-0" + (day + 1) + "T01:00"))
                throw new AssertionError(overnight);
        }
        if (!parse("过会儿1点开会", now).getString("start_at").startsWith("2026-12-02T13:00")
                || !parse("等会儿一点开会", now.withHour(23)).getString("start_at").startsWith("2026-12-03T01:00"))
            throw new AssertionError("relative clock");
        System.out.println(count + " corpus cases + 4 spoken date ranges + interview + 11 boundary cases + 2 reminder cases passed");
    }
}
