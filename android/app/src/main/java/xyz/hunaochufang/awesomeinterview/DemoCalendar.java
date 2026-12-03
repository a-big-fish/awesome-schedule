package xyz.hunaochufang.awesomeinterview;

import org.json.JSONArray;
import org.json.JSONObject;

import java.time.DayOfWeek;
import java.time.ZonedDateTime;
import java.time.temporal.TemporalAdjusters;

/** Guest preview data. Only NativeDashboard receives this snapshot. */
final class DemoCalendar {
    private DemoCalendar() { }

    static JSONObject snapshot(ZonedDateTime now) {
        now = now.withZoneSameInstant(CalendarProjection.DISPLAY_ZONE);
        var today = now.toLocalDate();
        var midnight = today.atStartOfDay(now.getZone());
        var sunday = today.with(TemporalAdjusters.nextOrSame(DayOfWeek.SUNDAY)).atStartOfDay(now.getZone());
        var monday = today.with(TemporalAdjusters.previousOrSame(DayOfWeek.MONDAY));
        int minute = now.getHour() * 60 + now.getMinute();
        var start = midnight.plusMinutes(Math.max(65, Math.min(1290, minute - 28)));
        var seriesStart = monday.minusWeeks(1).atTime(12, 45).atZone(now.getZone());

        JSONArray events = new JSONArray()
                .put(event("design", "需求评审", "meeting", start.minusMinutes(58), start.minusMinutes(12),
                        false, "示例 · 与后面的面试错开"))
                .put(event("interview", "后端面试", "interview", start, start.plusMinutes(58),
                        false, "示例 · 和笔试在同一天有部分时间重叠"))
                .put(event("exam", "在线笔试", "exam", start.plusMinutes(42), start.plusMinutes(84),
                        false, "示例 · 可在日视图查看并排安排"))
                .put(event("course", "算法课程", "course", start.plusMinutes(97), start.plusMinutes(142),
                        false, "示例 · 独立的课程时段"))
                .put(event("all-day", "校园招聘周", "recruiting", midnight.minusDays(1), midnight.plusDays(2),
                        true, "示例 · 跨三天的全天安排"))
                .put(event("overnight", "夜间维护", "meeting", midnight.plusHours(22).plusMinutes(30),
                        midnight.plusDays(1).plusHours(1), false, "示例 · 从今晚延续到次日"))
                .put(event("across-weeks", "跨周出差", "personal", sunday.plusHours(20),
                        sunday.plusDays(1).plusHours(10), false, "示例 · 从周日延续到下一周的周一"))
                .put(event("repeat", "每日英语练习", "personal", seriesStart, seriesStart.plusMinutes(25), false,
                        "示例 · 每天重复", new JSONArray().put(0).put(1).put(2).put(3).put(4).put(5).put(6)));
        JSONArray todos = new JSONArray()
                .put(NativeWorkspace.object("id", "demo-todo-prepare", "title", "整理面试项目经历",
                        "due_date", today.toString()))
                .put(NativeWorkspace.object("id", "demo-todo-review", "title", "复习常见算法题",
                        "due_date", today.toString(), "completed_at", now.toOffsetDateTime().toString()))
                .put(NativeWorkspace.object("id", "demo-todo-notes", "title", "补充复盘笔记",
                        "due_date", today.plusDays(1).toString()));
        return NativeWorkspace.object("events", events, "todos", todos);
    }

    private static JSONObject event(String id, String title, String type, ZonedDateTime start,
                                    ZonedDateTime end, boolean allDay, String note) {
        return event(id, title, type, start, end, allDay, note, new JSONArray());
    }

    private static JSONObject event(String id, String title, String type, ZonedDateTime start,
                                    ZonedDateTime end, boolean allDay, String note, JSONArray recurrence) {
        return NativeWorkspace.object("id", "demo-" + id, "title", title, "type", type, "note", note,
                "start_at", start.toOffsetDateTime().toString(), "end_at", end.toOffsetDateTime().toString(),
                "timezone", start.getZone().getId(), "all_day", allDay, "repeat_weekdays", recurrence);
    }
}
