package xyz.hunaochufang.awesomeinterview;

import org.json.JSONObject;

/** Pure reminder-channel rules shared by the scheduler and host tests. */
final class ReminderPolicy {
    private ReminderPolicy() { }

    /** Android schedules local reminders only when the event's phone channel is enabled. */
    static boolean phoneEnabled(JSONObject event) {
        return event.optBoolean("reminder_phone_enabled", true);
    }

    /** Windows schedules desktop reminders only when the event's Windows channel is enabled. */
    static boolean windowsEnabled(JSONObject event) {
        return event.optBoolean("reminder_windows_enabled", true);
    }
}
