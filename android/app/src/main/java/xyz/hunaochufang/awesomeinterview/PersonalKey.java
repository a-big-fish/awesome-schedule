package xyz.hunaochufang.awesomeinterview;

/** Pure validation for the device-only personal GLM key format. */
final class PersonalKey {
    private PersonalKey() { }

    static boolean valid(String value) {
        return value != null && value.length() <= 512 && value.matches("[!-~]+");
    }
}
