package xyz.hunaochufang.awesomeinterview;

import org.json.JSONArray;
import org.json.JSONObject;

/**
 * Pure sync status for the account panel and the pending-changes entry. The calendar/todo outbox and
 * the independent bagu favorite queue are counted separately, so an empty outbox can never claim the
 * whole account is synced while favorites are still waiting, and a missing snapshot is never reported
 * as "nothing pending".
 */
final class SyncStatus {
    enum State { NO_SNAPSHOT, NOTHING_PENDING, PENDING, FAILED, CONFIRMED }

    record Category(State state, int total, int pending, int failed) {
        boolean queued() { return total > 0; }

        /** Short state shown next to the category row. */
        String value() {
            return switch (state) {
                case NO_SNAPSHOT -> "无快照";
                case NOTHING_PENDING -> "无待提交";
                case PENDING -> "待同步 " + total + " 条";
                case FAILED -> pending > 0 ? "待同步 " + pending + " 条 · 失败 " + failed + " 条"
                        : "失败 " + failed + " 条";
                case CONFIRMED -> "已确认";
            };
        }
    }

    record Summary(Category calendar, Category bagu) {
        boolean anyQueued() { return calendar.queued() || bagu.queued(); }

        int total() { return calendar.total() + bagu.total(); }

        State state() {
            if (calendar.state() == State.NO_SNAPSHOT && bagu.state() == State.NO_SNAPSHOT)
                return State.NO_SNAPSHOT;
            if (calendar.failed() > 0 || bagu.failed() > 0) return State.FAILED;
            if (anyQueued()) return State.PENDING;
            // A missing snapshot can never be reported as globally confirmed, even if the other
            // category carries an old confirmation marker.
            if (calendar.state() == State.NO_SNAPSHOT || bagu.state() == State.NO_SNAPSHOT)
                return State.NO_SNAPSHOT;
            if (calendar.state() == State.CONFIRMED || bagu.state() == State.CONFIRMED)
                return State.CONFIRMED;
            return State.NOTHING_PENDING;
        }

        /** Entry value for the "待同步修改" row. */
        String value() {
            if (anyQueued()) return total() + " 条";
            return switch (state()) {
                case NO_SNAPSHOT -> "无快照";
                case NOTHING_PENDING -> "无待提交";
                case PENDING -> "待同步";
                case FAILED -> "失败";
                case CONFIRMED -> "已确认";
            };
        }

        /** Per-category summary used to explain the state beneath the entry value. */
        String detail() {
            return "日程/待办：" + calendar.value() + "；八股收藏：" + bagu.value() + "。";
        }
    }

    static final String CONFIRMED_CALENDAR_KEY = "sync-confirmed-calendar-";
    static final String CONFIRMED_BAGU_KEY = "sync-confirmed-bagu-";
    static final String FAILED_BAGU_KEY = "sync-failed-bagu-";

    private SyncStatus() { }

    static Category calendar(boolean hasSnapshot, JSONArray outbox, boolean confirmed) {
        if (!hasSnapshot) return new Category(State.NO_SNAPSHOT, 0, 0, 0);
        int pending = 0, failed = 0;
        for (int i = 0; outbox != null && i < outbox.length(); i++) {
            JSONObject operation = outbox.optJSONObject(i);
            if (operation == null) continue;
            if ("failed".equals(operation.optString("state"))) failed++;
            else pending++;
        }
        int total = pending + failed;
        State state = failed > 0 ? State.FAILED : pending > 0 ? State.PENDING
                : confirmed ? State.CONFIRMED : State.NOTHING_PENDING;
        return new Category(state, total, pending, failed);
    }

    static Category bagu(boolean ownerKnown, int pending, boolean lastFailed, boolean confirmed) {
        if (!ownerKnown) return new Category(State.NO_SNAPSHOT, 0, 0, 0);
        int count = Math.max(0, pending);
        if (count == 0)
            return new Category(confirmed ? State.CONFIRMED : State.NOTHING_PENDING, 0, 0, 0);
        if (lastFailed) return new Category(State.FAILED, count, 0, count);
        return new Category(State.PENDING, count, count, 0);
    }

    static Summary summarize(boolean hasSnapshot, JSONArray outbox, boolean ownerKnown, int baguPending,
                             boolean baguLastFailed, boolean calendarConfirmed, boolean baguConfirmed) {
        return new Summary(calendar(hasSnapshot, outbox, calendarConfirmed),
                bagu(ownerKnown, baguPending, baguLastFailed, baguConfirmed));
    }

    static String calendarConfirmedKey(String owner) { return CONFIRMED_CALENDAR_KEY + owner; }

    static String baguConfirmedKey(String owner) { return CONFIRMED_BAGU_KEY + owner; }

    static String baguFailedKey(String owner) { return FAILED_BAGU_KEY + owner; }
}
