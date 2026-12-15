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
        check(OfflineSavePolicy.afterLoginMessage(false, false, "").contains("其他账号")
                        && OfflineSavePolicy.afterLoginMessage(false, false, "").contains("不会写入新账号"),
                "non-form mismatch drops the old action instead of retrying it under the new account");
        check(OfflineSavePolicy.afterLoginDialog("保存日程").contains("保存日程"),
                "post-login dialog names the current save button");

        // B3: while the post-login owner check is pending, saving is always blocked, even with a cookie.
        check(OfflineSavePolicy.saveDecision(true, true) == OfflineSavePolicy.SaveDecision.WAIT_FOR_CHECK,
                "pending owner check blocks saving with a valid cookie");
        check(OfflineSavePolicy.saveDecision(true, false) == OfflineSavePolicy.SaveDecision.WAIT_FOR_CHECK,
                "pending owner check wins over the missing-session branch");
        check(OfflineSavePolicy.saveDecision(false, true) == OfflineSavePolicy.SaveDecision.SAVE,
                "a verified/settled session may save");
        check(OfflineSavePolicy.saveDecision(false, false) == OfflineSavePolicy.SaveDecision.LOGIN,
                "no session and no pending check requires login");

        // B3: an unverified login must fail closed rather than matching a draft by accident.
        check(!OfflineSavePolicy.ownerConfirmed(false, "owner-a", "owner-a"),
                "unverified login does not match the same owner");
        check(!OfflineSavePolicy.ownerConfirmed(false, "", "owner-b"),
                "unverified login does not match a fresh local form");
        check(!OfflineSavePolicy.ownerConfirmed(false, "owner-a", "owner-b"),
                "unverified login never matches another owner");
        check(OfflineSavePolicy.ownerConfirmed(true, "owner-a", "owner-a"),
                "verified same owner matches");
        check(OfflineSavePolicy.ownerConfirmed(true, "", "owner-b"),
                "verified fresh local form is allowed");
        check(!OfflineSavePolicy.ownerConfirmed(true, "owner-a", "owner-b"),
                "verified different owner does not match");

        check(OfflineSavePolicy.UNVERIFIED_FORM_MESSAGE.contains("无法确认登录账号")
                        && OfflineSavePolicy.UNVERIFIED_FORM_MESSAGE.contains("不会写入")
                        && OfflineSavePolicy.UNVERIFIED_FORM_MESSAGE.contains("放弃"),
                "unverified form message says the draft was dropped and not written");
        check(OfflineSavePolicy.UNVERIFIED_ACTION_MESSAGE.contains("无法确认登录账号")
                        && OfflineSavePolicy.UNVERIFIED_ACTION_MESSAGE.contains("不会写入"),
                "unverified action message says the action was not written");
        check(OfflineSavePolicy.SESSION_CHANGED_MESSAGE.contains("草稿已放弃")
                        && OfflineSavePolicy.SESSION_CHANGED_MESSAGE.contains("不会写入"),
                "mid-check session change message says the draft was dropped and not written");
        System.out.println("PASS: 35 offline save wording, draft-owner and fail-closed checks");
    }

    private static void check(boolean condition, String label) {
        if (!condition) throw new AssertionError(label);
    }
}
