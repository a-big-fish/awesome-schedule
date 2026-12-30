package xyz.hunaochufang.awesomeinterview;

import org.json.JSONObject;

/** Host regression test for the per-device reminder channel rule. Compile with ReminderPolicy.java and android-json. */
public final class ReminderPolicyTest {
    public static void main(String[] args) throws Exception {
        if (!ReminderPolicy.phoneEnabled(new JSONObject().put("title", "旧日程")))
            throw new AssertionError("Legacy events must keep phone reminders on");
        if (!ReminderPolicy.phoneEnabled(new JSONObject().put("reminder_phone_enabled", true)))
            throw new AssertionError("Enabled phone reminders must schedule");
        if (ReminderPolicy.phoneEnabled(new JSONObject().put("reminder_phone_enabled", false)))
            throw new AssertionError("Disabled phone reminders must not schedule");
        if (ReminderPolicy.phoneEnabled(new JSONObject().put("reminder_phone_enabled", false)
                .put("reminder_windows_enabled", true)))
            throw new AssertionError("Windows channel must not re-enable phone reminders");
        if (!ReminderPolicy.windowsEnabled(new JSONObject().put("title", "旧日程")))
            throw new AssertionError("Legacy events must keep Windows reminders on");
        if (ReminderPolicy.windowsEnabled(new JSONObject().put("reminder_windows_enabled", false)))
            throw new AssertionError("Disabled Windows reminders must not schedule");
        if (!ReminderPolicy.windowsEnabled(new JSONObject().put("reminder_phone_enabled", false)
                .put("reminder_windows_enabled", true)))
            throw new AssertionError("Phone channel must not disable Windows reminders");
        System.out.println("PASS: reminder channels default on and respect each per-event switch");
    }
}
