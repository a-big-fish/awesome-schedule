package xyz.hunaochufang.awesomeinterview;

/**
 * Host regression test for offline/session-expired wording and draft ownership (#15).
 * Compile with OfflineSavePolicy.java.
 */
public final class OfflineSavePolicyTest {
    public static void main(String[] args) {
        check(OfflineSavePolicy.canQueue(true), "a session may queue a local write");
        check(!OfflineSavePolicy.canQueue(false), "an expired session may not queue a write");

        String queueable = OfflineSavePolicy.offlineMessage(true);
        check(queueable.contains("联网后自动同步"), "session-valid offline message promises sync after reconnect");
        String readOnly = OfflineSavePolicy.offlineMessage(false);
        check(readOnly.contains("只读缓存") && readOnly.contains("重新登录"),
                "expired offline message says read-only and requires login");
        check(!readOnly.contains("联网后同步") && !readOnly.contains("自动同步"),
                "expired offline message never promises an automatic sync");

        check(OfflineSavePolicy.unsavedMessage(true, "确认并保存").contains("登录已过期，当前修改尚未保存"),
                "form save blocked message says the edit is unsaved");
        check(OfflineSavePolicy.unsavedMessage(true, "确认并保存").contains("确认并保存"),
                "form save blocked message tells the user how to finish saving");
        check(OfflineSavePolicy.unsavedMessage(true, "保存日程").contains("保存日程"),
                "manual form save blocked message names the manual save button");
        check(OfflineSavePolicy.unsavedMessage(false, "").contains("登录已过期，当前修改尚未保存"),
                "action save blocked message says the edit is unsaved");
        check(OfflineSavePolicy.unsavedMessage(false, "").contains("重试刚才的操作"),
                "action save blocked message asks to retry after login");

        check(OfflineSavePolicy.draftMatchesOwner("owner-a", "owner-a"), "same owner keeps the draft");
        check(!OfflineSavePolicy.draftMatchesOwner("owner-a", "owner-b"),
                "another account must not inherit the draft");
        check(OfflineSavePolicy.draftMatchesOwner("", "owner-b"), "fresh local form without owner is allowed");
        check(OfflineSavePolicy.draftMatchesOwner(null, "owner-b"), "null draft owner is treated as fresh");

        check(OfflineSavePolicy.afterLoginMessage(true, true, "确认并保存").contains("当前修改尚未保存"),
                "same-owner login reminds the user the edit is still unsaved");
        check(OfflineSavePolicy.afterLoginMessage(true, true, "确认并保存").contains("确认并保存"),
                "same-owner login asks for explicit confirmation");
        check(OfflineSavePolicy.afterLoginMessage(true, true, "保存日程").contains("保存日程"),
                "same-owner login names the manual save button");
        check(OfflineSavePolicy.afterLoginMessage(true, false, "确认并保存").contains("其他账号"),
                "different-owner login explains the old draft was dropped");
        check(OfflineSavePolicy.afterLoginMessage(true, false, "确认并保存").contains("放弃"),
                "different-owner login says the draft is discarded");
        check(OfflineSavePolicy.afterLoginMessage(false, true, "").equals("登录成功，请重试刚才的操作"),
                "non-form login asks to retry the action");
        check(OfflineSavePolicy.afterLoginDialog("保存日程").contains("保存日程"),
                "post-login dialog names the current save button");
        System.out.println("PASS: 21 offline save wording and draft-owner checks");
    }

    private static void check(boolean condition, String label) {
        if (!condition) throw new AssertionError(label);
    }
}
