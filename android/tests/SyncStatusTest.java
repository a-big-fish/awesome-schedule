package xyz.hunaochufang.awesomeinterview;

import org.json.JSONArray;
import org.json.JSONObject;

/**
 * Host regression test for the per-category sync panel state (#14).
 * Compile with SyncStatus.java and the Android org.json implementation.
 */
public final class SyncStatusTest {
    public static void main(String[] args) throws Exception {
        calendarStates();
        baguStates();
        summariesNeverClaimGlobalSync();
        keys();
        System.out.println("PASS: 45 sync status checks for calendar outbox and independent bagu queue");
    }

    private static void calendarStates() throws Exception {
        SyncStatus.Category noSnapshot = SyncStatus.calendar(false, outbox("pending"), true);
        check(noSnapshot.state() == SyncStatus.State.NO_SNAPSHOT, "calendar without snapshot is NO_SNAPSHOT");
        check("无快照".equals(noSnapshot.value()), "no snapshot value");

        SyncStatus.Category empty = SyncStatus.calendar(true, new JSONArray(), false);
        check(empty.state() == SyncStatus.State.NOTHING_PENDING, "empty outbox without confirmation is NOTHING_PENDING");
        check("无待提交".equals(empty.value()), "nothing pending value");

        SyncStatus.Category confirmed = SyncStatus.calendar(true, new JSONArray(), true);
        check(confirmed.state() == SyncStatus.State.CONFIRMED, "empty outbox after confirmation is CONFIRMED");
        check("已确认".equals(confirmed.value()), "confirmed value");

        SyncStatus.Category pending = SyncStatus.calendar(true, outbox("pending"), true);
        check(pending.state() == SyncStatus.State.PENDING, "one pending op is PENDING even with an old marker");
        check(pending.total() == 1 && pending.pending() == 1 && pending.failed() == 0, "pending counts");
        check("待同步 1 条".equals(pending.value()), "pending value");

        SyncStatus.Category failed = SyncStatus.calendar(true, outbox("failed"), true);
        check(failed.state() == SyncStatus.State.FAILED, "one failed op is FAILED");
        check(failed.failed() == 1 && failed.total() == 1, "failed counts");
        check("失败 1 条".equals(failed.value()), "failed value");

        SyncStatus.Category mixed = SyncStatus.calendar(true, outbox("pending", "failed"), true);
        check(mixed.state() == SyncStatus.State.FAILED, "mixed queue reports FAILED");
        check(mixed.total() == 2 && mixed.pending() == 1 && mixed.failed() == 1, "mixed counts");
        check("待同步 1 条 · 失败 1 条".equals(mixed.value()), "mixed value names both pending and failed counts");
    }

    private static void baguStates() {
        check(SyncStatus.bagu(false, 3, false, true).state() == SyncStatus.State.NO_SNAPSHOT,
                "bagu without an owner is NO_SNAPSHOT");
        check(SyncStatus.bagu(true, 0, false, false).state() == SyncStatus.State.NOTHING_PENDING,
                "empty bagu queue is NOTHING_PENDING");
        check("无待提交".equals(SyncStatus.bagu(true, 0, false, false).value()), "bagu nothing pending value");
        check(SyncStatus.bagu(true, 0, false, true).state() == SyncStatus.State.CONFIRMED,
                "confirmed empty bagu queue is CONFIRMED");
        check("已确认".equals(SyncStatus.bagu(true, 0, false, true).value()), "bagu confirmed value");

        SyncStatus.Category pending = SyncStatus.bagu(true, 2, false, false);
        check(pending.state() == SyncStatus.State.PENDING && pending.total() == 2 && pending.failed() == 0,
                "pending bagu queue is PENDING");
        check("待同步 2 条".equals(pending.value()), "bagu pending value");

        SyncStatus.Category failed = SyncStatus.bagu(true, 2, true, false);
        check(failed.state() == SyncStatus.State.FAILED && failed.failed() == 2 && failed.total() == 2,
                "failed bagu upload is FAILED");
        check("失败 2 条".equals(failed.value()), "bagu failed value");
    }

    private static void summariesNeverClaimGlobalSync() throws Exception {
        // The reproduction: empty calendar outbox, one pending favorite.
        SyncStatus.Summary baguOnly = SyncStatus.summarize(true, new JSONArray(), true, 1, false, false, false);
        check(baguOnly.anyQueued() && baguOnly.total() == 1, "bagu-only queue is counted");
        check(baguOnly.state() == SyncStatus.State.PENDING, "bagu-only summary is PENDING");
        check("1 条".equals(baguOnly.value()), "bagu-only summary shows one pending item");
        check("日程/待办：无待提交；八股收藏：待同步 1 条。".equals(baguOnly.detail()),
                "bagu-only detail names both categories");
        check(!baguOnly.value().contains("已同步") && !baguOnly.detail().contains("已同步"),
                "bagu-only summary never says everything is synced");

        SyncStatus.Summary noSnapshot = SyncStatus.summarize(false, null, false, 0, false, false, false);
        check(noSnapshot.state() == SyncStatus.State.NO_SNAPSHOT && "无快照".equals(noSnapshot.value()),
                "missing snapshot is reported as NO_SNAPSHOT");

        SyncStatus.Summary noSnapshotButBagu = SyncStatus.summarize(false, null, true, 1, false, false, false);
        check(noSnapshotButBagu.state() == SyncStatus.State.PENDING && "1 条".equals(noSnapshotButBagu.value()),
                "missing snapshot still surfaces a pending favorite queue");
        check("日程/待办：无快照；八股收藏：待同步 1 条。".equals(noSnapshotButBagu.detail()),
                "missing snapshot detail is explicit");

        SyncStatus.Summary bothEmpty = SyncStatus.summarize(true, new JSONArray(), true, 0, false, false, false);
        check(bothEmpty.state() == SyncStatus.State.NOTHING_PENDING && "无待提交".equals(bothEmpty.value()),
                "empty calendar and bagu is NOTHING_PENDING");
        check(!bothEmpty.anyQueued(), "both empty has no queue");

        SyncStatus.Summary bothPending = SyncStatus.summarize(true, outbox("pending"), true, 1, false, false, false);
        check(bothPending.state() == SyncStatus.State.PENDING && "2 条".equals(bothPending.value()),
                "pending calendar and bagu add up");

        SyncStatus.Summary failed = SyncStatus.summarize(true, outbox("failed"), true, 0, false, true, false);
        check(failed.state() == SyncStatus.State.FAILED && "1 条".equals(failed.value()),
                "a failed outbox item is surfaced in the summary");

        SyncStatus.Summary confirmed = SyncStatus.summarize(true, new JSONArray(), true, 0, false, true, true);
        check(confirmed.state() == SyncStatus.State.CONFIRMED && "已确认".equals(confirmed.value()),
                "confirmed queues are CONFIRMED");

        SyncStatus.Summary oneConfirmed = SyncStatus.summarize(true, new JSONArray(), true, 0, false, true, false);
        check(oneConfirmed.state() == SyncStatus.State.CONFIRMED, "one confirmed category is CONFIRMED");

        SyncStatus.Summary baguFailed = SyncStatus.summarize(true, new JSONArray(), true, 1, true, true, false);
        check(baguFailed.state() == SyncStatus.State.FAILED && "1 条".equals(baguFailed.value()),
                "a failed bagu upload is surfaced as FAILED");

        SyncStatus.Summary missingOwner = SyncStatus.summarize(false, null, false, 2, false, false, false);
        check(missingOwner.state() == SyncStatus.State.NO_SNAPSHOT,
                "bagu count without an owner cannot be trusted and stays NO_SNAPSHOT");

        SyncStatus.Summary missingSnapshotButConfirmedBagu =
                SyncStatus.summarize(false, null, true, 0, false, false, true);
        check(missingSnapshotButConfirmedBagu.state() == SyncStatus.State.NO_SNAPSHOT
                        && "无快照".equals(missingSnapshotButConfirmedBagu.value()),
                "an old bagu confirmation cannot turn a missing calendar snapshot into CONFIRMED");

        SyncStatus.Summary missingOwnerButCalendarConfirmed =
                SyncStatus.summarize(true, new JSONArray(), false, 0, false, true, false);
        check(missingOwnerButCalendarConfirmed.state() == SyncStatus.State.NO_SNAPSHOT,
                "a missing bagu owner keeps the summary at NO_SNAPSHOT");
    }

    private static void keys() {
        check("sync-confirmed-calendar-owner-a".equals(SyncStatus.calendarConfirmedKey("owner-a")),
                "calendar confirmed key is owner scoped");
        check("sync-confirmed-bagu-owner-a".equals(SyncStatus.baguConfirmedKey("owner-a")),
                "bagu confirmed key is owner scoped");
        check("sync-failed-bagu-owner-a".equals(SyncStatus.baguFailedKey("owner-a")),
                "bagu failed key is owner scoped");
    }

    private static JSONArray outbox(String... states) throws Exception {
        JSONArray result = new JSONArray();
        for (int i = 0; i < states.length; i++)
            result.put(new JSONObject().put("id", "op-" + i).put("state", states[i]));
        return result;
    }

    private static void check(boolean condition, String label) {
        if (!condition) throw new AssertionError(label);
    }
}
