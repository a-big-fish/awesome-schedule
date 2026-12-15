package xyz.hunaochufang.awesomeinterview;

/**
 * Pure wording and ownership rules for offline reading and saving.
 *
 * A valid session may queue a local change while the network is down. Without a session the cache is
 * read-only: the app must not promise to sync later, the save entry must say the change is unsaved,
 * and a draft from another account must never be carried into a new login.
 */
final class OfflineSavePolicy {
    static final String QUEUEABLE_MESSAGE = "已打开本机缓存；当前会话有效，修改会先保存在本机，联网后自动同步";
    static final String READ_ONLY_MESSAGE = "登录已过期，当前为本机只读缓存；保存修改前需要重新登录";
    static final String UNSAVED_TITLE = "需要重新登录";
    static final String UNSAVED_PREFIX = "登录已过期，当前修改尚未保存。";
    static final String UNSAVED_ACTION_MESSAGE = "登录已过期，当前修改尚未保存。\n请重新登录后重试刚才的操作。";
    static final String DRAFT_MISSING_MESSAGE = "登录已过期，当前修改尚未保存；登录成功后草稿仍会保留，可再确认。";

    private OfflineSavePolicy() { }

    /** Only a session may enqueue a local write that is expected to sync later. */
    static boolean canQueue(boolean hasSession) { return hasSession; }

    static String offlineMessage(boolean hasSession) {
        return canQueue(hasSession) ? QUEUEABLE_MESSAGE : READ_ONLY_MESSAGE;
    }

    static String unsavedMessage(boolean formOpen, String saveLabel) {
        return formOpen ? UNSAVED_PREFIX + "\n请重新登录后回到此表单，再次点击「" + button(saveLabel) + "」。"
                : UNSAVED_ACTION_MESSAGE;
    }

    /** A draft without a known owner is a fresh local form; otherwise it must match the new login. */
    static boolean draftMatchesOwner(String draftOwner, String loginOwner) {
        if (draftOwner == null || draftOwner.isEmpty()) return true;
        return draftOwner.equals(loginOwner);
    }

    static String afterLoginMessage(boolean formOpen, boolean sameOwner, String saveLabel) {
        if (!formOpen) return "登录成功，请重试刚才的操作";
        if (!sameOwner) return "已登录其他账号，原账号的未保存草稿已放弃，不会写入本机或同步";
        return "登录成功，当前修改尚未保存，请核对表单后再次点击「" + button(saveLabel) + "」";
    }

    static String afterLoginDialog(String saveLabel) {
        return "当前修改尚未保存。请核对表单后，再次点击「" + button(saveLabel) + "」。";
    }

    private static String button(String saveLabel) {
        return saveLabel == null || saveLabel.isEmpty() ? "保存" : saveLabel;
    }
}
