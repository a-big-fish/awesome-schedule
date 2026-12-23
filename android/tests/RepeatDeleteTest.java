package xyz.hunaochufang.awesomeinterview;

import org.json.JSONArray;
import org.json.JSONObject;

/** Host regression test for soft-deleted repeat series and calendar visibility. */
public final class RepeatDeleteTest {
    public static void main(String[] args) throws Exception {
        softDeleteProjection();
        softDeleteReceipts();
        calendarVisibility();
        System.out.println("PASS: repeat soft delete, completions and calendar visibility");
    }

    private static JSONObject repeatEvent() throws Exception {
        return new JSONObject()
                .put("id", "series")
                .put("title", "每日站会")
                .put("type", "personal")
                .put("start_at", "2026-12-14T09:00:00+08:00")
                .put("end_at", "2026-12-14T09:30:00+08:00")
                .put("timezone", "Asia/Shanghai")
                .put("repeat_weekdays", new JSONArray("[0,1,2,3,4]"))
                .put("repeat_completions", new JSONObject().put("2026-12-14", "2026-12-14T09:20:00+08:00"))
                .put("repeat_completion_notes", new JSONObject().put("2026-12-14", "已完成"));
    }

    private static void softDeleteProjection() throws Exception {
        JSONObject series = repeatEvent();
        JSONObject state = new JSONObject().put("events", new JSONArray().put(series));
        JSONObject delete = new JSONObject().put("action", "delete").put("event_id", "series");
        NativeOutbox.enqueue(state, "delete-series", "events", delete);
        JSONObject projected = state.getJSONArray("events").getJSONObject(0);
        if (!CalendarProjection.isDeleted(projected)
                || !projected.getJSONObject("repeat_completions").has("2026-12-14")
                || !"已完成".equals(projected.getJSONObject("repeat_completion_notes").getString("2026-12-14")))
            throw new AssertionError("Deleting a repeat series must keep its completed occurrences");

        JSONObject single = new JSONObject()
                .put("id", "single").put("title", "单次日程").put("type", "personal")
                .put("start_at", "2026-12-14T10:00:00+08:00")
                .put("end_at", "2026-12-14T11:00:00+08:00");
        JSONObject singleState = new JSONObject().put("events", new JSONArray().put(single));
        NativeOutbox.enqueue(singleState, "delete-single", "events",
                new JSONObject().put("action", "delete").put("event_id", "single"));
        if (singleState.getJSONArray("events").length() != 0)
            throw new AssertionError("Deleting a single event should still remove it locally");
    }

    private static void softDeleteReceipts() throws Exception {
        JSONObject series = repeatEvent();
        JSONObject state = new JSONObject().put("events", new JSONArray().put(series));
        JSONObject delete = new JSONObject().put("action", "delete").put("event_id", "series");
        NativeOutbox.enqueue(state, "delete-series", "events", delete);
        JSONObject receipt = new JSONObject().put("user_id", "owner").put("operation_id", "delete-series")
                .put("server_time", "2026-12-14T12:00:00+08:00")
                .put("event", JSONObject.NULL).put("deleted_id", "series");
        NativeOutbox.acknowledge(state, NativeOutbox.next(state), receipt);
        JSONObject kept = state.getJSONArray("events").getJSONObject(0);
        if (!CalendarProjection.isDeleted(kept)
                || !kept.getJSONObject("repeat_completions").has("2026-12-14"))
            throw new AssertionError("A deleted_id receipt must soft-delete a repeat series");

        JSONObject record = repeatEvent().put("deleted_at", "2026-12-14T12:00:00+08:00");
        JSONObject recordState = new JSONObject().put("events", new JSONArray().put(repeatEvent()));
        NativeOutbox.enqueue(recordState, "delete-series", "events", delete);
        NativeOutbox.acknowledge(recordState, NativeOutbox.next(recordState),
                new JSONObject().put("user_id", "owner").put("operation_id", "delete-series")
                        .put("server_time", "2026-12-14T12:00:00+08:00")
                        .put("event", record).put("deleted_id", JSONObject.NULL));
        JSONObject fromRecord = recordState.getJSONArray("events").getJSONObject(0);
        if (!CalendarProjection.isDeleted(fromRecord)
                || !fromRecord.getJSONObject("repeat_completions").has("2026-12-14"))
            throw new AssertionError("An event receipt with deleted_at must replace the local record");
    }

    private static void calendarVisibility() throws Exception {
        JSONObject deleted = repeatEvent().put("deleted_at", "2026-12-14T12:00:00+08:00");
        JSONObject occurrence = CalendarProjection.occurrence(deleted, java.time.LocalDate.parse("2026-12-14"));
        if (occurrence == null || !CalendarProjection.isCompleted(occurrence)
                || !"已完成".equals(occurrence.getString("completion_note")))
            throw new AssertionError("A deleted series must keep its completed occurrence");
        if (CalendarProjection.visibleInCalendar(deleted, true, false)
                || CalendarProjection.visibleInCalendar(occurrence, true, false)
                || !CalendarProjection.visibleInCalendar(occurrence, true, true))
            throw new AssertionError("Active calendar hides deleted events; completed history keeps them");
        JSONObject active = repeatEvent();
        if (!CalendarProjection.visibleInCalendar(active, true, false)
                || CalendarProjection.visibleInCalendar(active.put("completed_at", "2026-12-14T09:20:00+08:00"),
                true, false))
            throw new AssertionError("Active calendar still hides completed events");
        if (!CalendarProjection.visibleInCalendar(active, false, false))
            throw new AssertionError("Home timeline keeps its existing completed behavior");
    }
}
