package xyz.hunaochufang.awesomeinterview;

import org.json.JSONArray;
import org.json.JSONObject;

/** Host regression test. Compile with NativeOutbox.java, CalendarProjection.java, ReminderPolicy.java and the Android org.json implementation. */
public final class NativeOutboxTest {
    public static void main(String[] args) throws Exception {
        JSONObject original = new JSONObject().put("id", "fixture").put("title", "旧标题")
                .put("type", "personal").put("start_at", "2026-12-14T09:00:00+08:00")
                .put("end_at", "2026-12-14T10:00:00+08:00")
                .put("reminder_offsets_minutes", new JSONArray("[0,10,30,60,180,1440]"))
                .put("reminder_phone_enabled", false).put("reminder_windows_enabled", false);
        JSONObject edit = new JSONObject().put("action", "edit").put("event_id", "fixture")
                .put("base_event", NativeOutbox.editBase(original))
                .put("event", NativeOutbox.editBase(original).put("title", "新标题"));
        original.put("note", "另一设备的备注").getJSONArray("reminder_offsets_minutes").put(5, 30);
        JSONObject state = new JSONObject().put("events", new JSONArray().put(original));
        NativeOutbox.enqueue(state, "edit-id", "events", edit);
        JSONObject restored = new JSONObject(state.toString());
        JSONObject pending = NativeOutbox.next(restored);
        JSONObject base = pending.getJSONObject("command").getJSONObject("base_event");
        if (!base.has("note") || !base.isNull("note") || !"旧标题".equals(base.getString("title"))
                || !"[0,10,30,60,180,1440]".equals(base.getJSONArray("reminder_offsets_minutes").toString()))
            throw new AssertionError("Original fields changed after reload");
        if (base.optBoolean("reminder_phone_enabled", true) || base.optBoolean("reminder_windows_enabled", true))
            throw new AssertionError("Reminder channel switches must be preserved");
        JSONObject legacyBase = NativeOutbox.editBase(new JSONObject().put("title", "旧日程"));
        if (!legacyBase.optBoolean("reminder_phone_enabled") || !legacyBase.optBoolean("reminder_windows_enabled"))
            throw new AssertionError("Legacy events must default both reminder channels to on");
        JSONObject retry = new JSONObject(pending.toString());
        JSONArray conflicts = new JSONArray().put("会议");
        if (NativeOutbox.retryOverlappingSave(retry, 412, conflicts)
                || NativeOutbox.retryOverlappingSave(retry, 409, new JSONArray())
                || !NativeOutbox.retryOverlappingSave(retry, 409, conflicts)
                || NativeOutbox.retryOverlappingSave(retry, 409, conflicts))
            throw new AssertionError("Only retry confirmed time overlaps once");
        JSONObject createRetry = new JSONObject().put("kind", "events")
                .put("command", new JSONObject().put("action", "create"));
        if (!NativeOutbox.retryOverlappingSave(createRetry, 409, conflicts)
                || !createRetry.getJSONObject("command").optBoolean("confirm_overlap")
                || NativeOutbox.retryOverlappingSave(createRetry, 409, conflicts))
            throw new AssertionError("Creating an event should auto-confirm time overlaps once");
        JSONObject ideaRetry = new JSONObject().put("kind", "ideas")
                .put("command", new JSONObject().put("action", "create"));
        if (NativeOutbox.retryOverlappingSave(ideaRetry, 409, conflicts))
            throw new AssertionError("Only event saves auto-confirm time overlaps");
        NativeOutbox.fail(restored, pending, 412, "日程修改冲突");
        if (NativeOutbox.next(restored) != null || pending.optInt("status") != 412
                || pending.getJSONObject("command").has("confirm_overlap")
                || !"另一设备的备注".equals(restored.getJSONArray("events").getJSONObject(0).getString("note")))
            throw new AssertionError("Conflicting edit should fail without replacing confirmed data");
        JSONObject merged = new JSONObject(original.toString()).put("title", "新标题");
        NativeOutbox.acknowledge(state, NativeOutbox.next(state), new JSONObject().put("event", merged));
        if (NativeOutbox.next(state) != null || !"另一设备的备注".equals(
                state.getJSONArray("events").getJSONObject(0).getString("note")))
            throw new AssertionError("Server merge should replace the optimistic projection");
        String marker = "完成凭证 ![备注图片](/my-schedule/note-images/" + "a".repeat(64) + ".png)";
        JSONObject completion = new JSONObject().put("action", "completion").put("event_id", "fixture")
                .put("completed", true).put("completion_note", marker);
        NativeOutbox.enqueue(state, "complete", "events", completion);
        JSONObject done = state.getJSONArray("events").getJSONObject(0);
        if (!marker.equals(done.getString("completion_note")) || !"另一设备的备注".equals(done.getString("note")))
            throw new AssertionError("Completion note must be independent of event note");
        JSONObject undo = new JSONObject(completion.toString()).put("completed", false);
        undo.remove("completion_note");
        NativeOutbox.enqueue(state, "restore", "events", undo);
        if (!state.getJSONArray("events").getJSONObject(0).isNull("completion_note"))
            throw new AssertionError("Restoring should clear the completion note");
        JSONObject series = new JSONObject(original.toString()).put("repeat_weekdays", new JSONArray("[0,1]"));
        JSONObject recurring = new JSONObject().put("events", new JSONArray().put(series));
        NativeOutbox.enqueue(recurring, "mon", "events", completion.put("occurrence_day", "2026-12-14"));
        NativeOutbox.enqueue(recurring, "tue", "events", new JSONObject(completion.toString())
                .put("occurrence_day", "2026-12-15").put("completion_note", "第二天"));
        recurring = new JSONObject(recurring.toString());
        NativeOutbox.project(recurring);
        JSONObject parent = recurring.getJSONArray("events").getJSONObject(0);
        var monday = java.time.LocalDate.parse("2026-12-14");
        if (!marker.equals(CalendarProjection.occurrence(parent, monday).getString("completion_note")))
            throw new AssertionError("Missing completion after offline reload");
        NativeOutbox.enqueue(recurring, "mon-undo", "events", undo.put("occurrence_day", "2026-12-14"));
        parent = recurring.getJSONArray("events").getJSONObject(0);
        if (!CalendarProjection.occurrence(parent, monday).isNull("completion_note")
                || !"第二天".equals(CalendarProjection.occurrence(parent, monday.plusDays(1)).getString("completion_note")))
            throw new AssertionError("Restoring one day must not affect another day");
        System.out.println("PASS: completion remarks and series isolation");
        System.out.println("PASS: edit baseline, reminder array, offline reload, 412, merged receipt");
    }
}
