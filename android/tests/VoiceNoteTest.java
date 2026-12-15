package xyz.hunaochufang.awesomeinterview;

/**
 * Host regression test for voice transcript note composition (#16).
 * Compile with VoiceNote.java.
 */
public final class VoiceNoteTest {
    private static final String RAW = "明天上午九点讨论苹果";
    private static final String CORRECTED = "明天上午九点讨论香蕉";
    private static final String MARKER = "[语音识别结果]：";

    public static void main(String[] args) {
        check(MARKER.equals(VoiceNote.MARKER), "marker format keeps the historical full-width colon");

        // Default: the raw transcript is never appended, and any parsed note is preserved.
        check("".equals(VoiceNote.compose("", RAW, false)), "unchecked empty note stays empty");
        check("已解析备注".equals(VoiceNote.compose("已解析备注", RAW, false)),
                "unchecked keeps the parsed note untouched");
        check("已解析备注".equals(VoiceNote.compose("  已解析备注  ", RAW, false)),
                "unchecked trims the parsed note only");
        check("".equals(VoiceNote.compose(null, RAW, false)), "unchecked null note stays empty");

        // Opt-in: append the raw transcript under the existing marker.
        check((MARKER + RAW).equals(VoiceNote.compose("", RAW, true)),
                "checked empty note becomes the marker line");
        check(("已解析备注\n\n" + MARKER + RAW).equals(VoiceNote.compose("已解析备注", RAW, true)),
                "checked preserves the parsed note before the marker");
        check((MARKER + RAW).equals(VoiceNote.compose("", "  " + RAW + "  ", true)),
                "raw transcript is trimmed");
        check("已解析备注".equals(VoiceNote.compose("已解析备注", "  ", true)),
                "blank raw transcript does not add an empty marker");
        check(("已解析备注\n\n" + MARKER + RAW).equals(
                        VoiceNote.compose("已解析备注\n\n" + MARKER + RAW, RAW, true)),
                "an existing marker is not duplicated");

        // Manual fill uses the corrected text, never silently replacing it with the raw transcript.
        check(CORRECTED.equals(VoiceNote.manual(CORRECTED, RAW, false)),
                "manual fill with unchecked option carries only the corrected text");
        check(!VoiceNote.manual(CORRECTED, RAW, false).contains("苹果"),
                "manual fill with unchecked option does not contain the raw transcript");
        check((CORRECTED + "\n\n" + MARKER + RAW).equals(VoiceNote.manual(CORRECTED, RAW, true)),
                "manual fill with checked option keeps both corrected text and raw transcript");
        check(VoiceNote.manual("", RAW, false).equals(RAW),
                "manual fill with cleared input falls back to the visible transcript");
        check(VoiceNote.manual("", RAW, true).equals(MARKER + RAW),
                "manual fill with cleared input and checked option uses the marker line");
        check(VoiceNote.manual("  " + CORRECTED + "  ", RAW, false).equals(CORRECTED),
                "manual fill trims the corrected text");
        check(VoiceNote.manual(RAW, RAW, true).equals(MARKER + RAW),
                "manual fill when corrected equals raw avoids duplicating the text");
        check(VoiceNote.manual(CORRECTED, "", true).equals(CORRECTED),
                "manual fill without a raw transcript carries the corrected text");

        check(VoiceNote.carries(CORRECTED + "\n\n" + MARKER + RAW, RAW), "carries detects the marker");
        check(!VoiceNote.carries(CORRECTED, RAW), "carries is false without the marker");
        check(!VoiceNote.carries(CORRECTED, ""), "carries is false without a transcript");
        System.out.println("PASS: 21 voice note composition checks");
    }

    private static void check(boolean condition, String label) {
        if (!condition) throw new AssertionError(label);
    }
}
