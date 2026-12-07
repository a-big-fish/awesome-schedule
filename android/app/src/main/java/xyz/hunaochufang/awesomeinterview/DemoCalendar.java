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
        JSONArray events = new JSONArray()
                .put(event("feature", "实现日历功能", "personal", midnight.plusHours(9), midnight.plusHours(12),
                        false, "示例 · 上午开发任务"))
                .put(event("morning-meeting", "项目晨会", "meeting", midnight.plusHours(10), midnight.plusHours(11),
                        false, "示例 · 与上午开发任务重叠"))
                .put(event("afternoon-meeting", "需求评审", "meeting", midnight.plusHours(13), midnight.plusHours(14),
                        false, "示例 · 与调试任务重叠"))
                .put(event("debug", "调试日程同步", "personal", midnight.plusHours(13), midnight.plusHours(16),
                        false, "示例 · 三小时调试任务", new JSONArray(), 18))
                .put(event("interview", "后端开发面试", "interview", midnight.plusHours(17), midnight.plusHours(18),
                        false, "示例 · 今日最高优先级", new JSONArray(), 20))
                .put(event("happy", "要开心！", "personal", midnight.minusDays(7), midnight.minusDays(7).plusHours(23).plusMinutes(59),
                        true, "示例 · 每天重复的全天日程",
                        new JSONArray().put(0).put(1).put(2).put(3).put(4).put(5).put(6)))
                .put(event("overnight", "夜间维护", "meeting", midnight.plusHours(22).plusMinutes(30),
                        midnight.plusDays(1).plusHours(1), false, "示例 · 从今晚延续到次日"))
                .put(event("across-weeks", "跨周出差", "personal", sunday.minusDays(1).plusHours(20),
                        sunday.plusDays(1).plusHours(10), false, "示例 · 从周六延续到周一"));
        JSONArray todos = new JSONArray()
                .put(NativeWorkspace.object("id", "demo-todo-prepare", "title", "整理面试项目经历",
                        "due_date", today.toString()))
                .put(NativeWorkspace.object("id", "demo-todo-intro", "title", "准备面试自我介绍",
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
        return event(id, title, type, start, end, allDay, note, recurrence, 10);
    }

    private static JSONObject event(String id, String title, String type, ZonedDateTime start, ZonedDateTime end,
                                    boolean allDay, String note, JSONArray recurrence, int priority) {
        return NativeWorkspace.object("id", "demo-" + id, "title", title, "type", type, "note", note,
                "start_at", start.toOffsetDateTime().toString(), "end_at", end.toOffsetDateTime().toString(),
                "timezone", start.getZone().getId(), "all_day", allDay, "repeat_weekdays", recurrence, "priority", priority, "priority_scale", 20);
    }
}
