package xyz.hunaochufang.awesomeinterview;

import org.json.JSONArray;
import org.json.JSONObject;

/** Host regression test. Compile with NativeOutbox.java and the Android org.json implementation. */
public final class NativeOutboxTest {
    public static void main(String[] args) throws Exception {
        JSONObject original = new JSONObject().put("id", "fixture").put("title", "旧标题")
                .put("type", "personal").put("start_at", "2026-12-14T09:00:00+08:00")
                .put("end_at", "2026-12-14T10:00:00+08:00")
                .put("reminder_offsets_minutes", new JSONArray("[0,10,30,60,180,1440]"));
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
        System.out.println("PASS: edit baseline, reminder array, offline reload, 412, merged receipt");
    }
}
