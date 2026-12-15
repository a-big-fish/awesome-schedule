package xyz.hunaochufang.awesomeinterview;

/**
 * Pure wording and ownership rules for offline reading and saving.
 *
 * A valid session may queue a local change while the network is down. Without a session the cache is
 * read-only: the app must not promise to sync later, the save entry must say the change is unsaved,
 * and a draft from another account must never be carried into a new login.
 */
final class OfflineSavePolicy {
    /** What a save attempt may do while a post-login owner check is pending. */
    enum SaveDecision { SAVE, WAIT_FOR_CHECK, LOGIN }

    static final String QUEUEABLE_MESSAGE = "已打开本机缓存；当前会话有效，修改会先保存在本机，联网后自动同步";
    static final String READ_ONLY_MESSAGE = "登录已过期，当前为本机只读缓存；保存修改前需要重新登录";
    static final String UNSAVED_TITLE = "需要重新登录";
    static final String UNSAVED_PREFIX = "登录已过期，当前修改尚未保存。";
    static final String UNSAVED_ACTION_MESSAGE = "登录已过期，当前修改尚未保存。\n请重新登录后重试刚才的操作。";
    static final String DRAFT_MISSING_MESSAGE = "登录已过期，当前修改尚未保存；登录成功后草稿仍会保留，可再确认。";
    static final String UNVERIFIED_FORM_MESSAGE =
            "无法确认登录账号，当前草稿已放弃，不会写入本机或同步。\n请重新登录后再编辑。";
    static final String UNVERIFIED_ACTION_MESSAGE =
            "无法确认登录账号，刚才的操作未保存，也不会写入本机；请稍后重试。";
    static final String SESSION_CHANGED_MESSAGE =
            "登录状态已变更，当前草稿已放弃，不会写入本机或同步；请重新登录后再编辑。";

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

    /**
     * A pending post-login owner check always blocks saving, even when the new cookie already exists,
     * so a draft can never be queued against the wrong snapshot while the owner is unknown.
     */
    static SaveDecision saveDecision(boolean checkingOwner, boolean hasSession) {
        if (checkingOwner) return SaveDecision.WAIT_FOR_CHECK;
        return hasSession ? SaveDecision.SAVE : SaveDecision.LOGIN;
    }

    /** A draft without a known owner is a fresh local form; otherwise it must match the new login. */
    static boolean draftMatchesOwner(String draftOwner, String loginOwner) {
        if (draftOwner == null || draftOwner.isEmpty()) return true;
        return draftOwner.equals(loginOwner);
    }

    /** Fail closed: an unverified login never counts as a matching owner. */
    static boolean ownerConfirmed(boolean verified, String draftOwner, String loginOwner) {
        return verified && draftMatchesOwner(draftOwner, loginOwner);
    }

    static String afterLoginMessage(boolean formOpen, boolean sameOwner, String saveLabel) {
        if (!sameOwner) return formOpen
                ? "已登录其他账号，原账号的未保存草稿已放弃，不会写入本机或同步"
                : "已登录其他账号，刚才的操作未保存，不会写入新账号；请在当前账号下重新操作";
        if (!formOpen) return "登录成功，请重试刚才的操作";
        return "登录成功，当前修改尚未保存，请核对表单后再次点击「" + button(saveLabel) + "」";
    }

    static String afterLoginDialog(String saveLabel) {
        return "当前修改尚未保存。请核对表单后，再次点击「" + button(saveLabel) + "」。";
    }

    private static String button(String saveLabel) {
        return saveLabel == null || saveLabel.isEmpty() ? "保存" : saveLabel;
    }
}
