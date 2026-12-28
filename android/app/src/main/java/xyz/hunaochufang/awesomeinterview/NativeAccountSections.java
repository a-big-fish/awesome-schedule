package xyz.hunaochufang.awesomeinterview;

/**
 * Pure ordering of the "My" page sections.
 *
 * <p>The daily statistics dashboard sits at the top of the page, before the profile form. When
 * the user is signed out the login prompt stays first and the stats card follows it, so both are
 * visible without scrolling. Keeping the order here lets host tests lock the layout without an
 * Android device.
 */
final class NativeAccountSections {
    static final String ACCOUNT = "account";
    static final String STATS = "stats";
    static final String PROFILE = "profile";
    static final String INTERVIEW = "interview";
    static final String REMINDER = "reminder";
    static final String MODEL = "model";
    static final String ENTRY = "entry";
    static final String SYNC = "sync";
    static final String VERSION = "version";
    static final String SIGNOUT = "signout";

    private NativeAccountSections() {}

    /** Section order for the "My" page; the stats dashboard is always at the top. */
    static String[] order(boolean loggedIn) {
        if (loggedIn) {
            return new String[]{STATS, PROFILE, INTERVIEW, REMINDER, MODEL, ENTRY, SYNC, VERSION, SIGNOUT};
        }
        return new String[]{ACCOUNT, STATS, ENTRY, VERSION};
    }
}
