package xyz.hunaochufang.awesomeinterview;

/**
 * Pure composition of the optional voice transcript note. The raw transcript is only appended when
 * the user explicitly opts in; any note produced by local or cloud parsing is otherwise preserved
 * unchanged. The marker format stays compatible with existing events.
 */
final class VoiceNote {
    static final String MARKER = "[语音识别结果]：";

    private VoiceNote() { }

    /** Append the raw transcript using the historical marker, without duplicating an existing tail. */
    static String append(String note, String transcript) {
        String base = note == null ? "" : note.trim();
        String raw = transcript == null ? "" : transcript.trim();
        if (raw.isEmpty()) return base;
        String marker = MARKER + raw;
        if (base.isEmpty() || base.equals(raw)) return marker;
        if (base.endsWith(marker)) return base;
        return base + "\n\n" + marker;
    }

    /** Preserve the parsed note and append the raw transcript only when the user opted in. */
    static String compose(String parsedNote, String transcript, boolean attach) {
        String base = parsedNote == null ? "" : parsedNote.trim();
        if (!attach) return base;
        return append(base, transcript);
    }

    /** Manual fill starts from the user's corrected text; the raw transcript is optional. */
    static String manual(String corrected, String transcript, boolean attach) {
        String base = corrected == null ? "" : corrected.trim();
        String raw = transcript == null ? "" : transcript.trim();
        if (base.isEmpty()) base = raw;
        return compose(base, raw, attach);
    }

    /** True when the note already carries the raw transcript under the marker. */
    static boolean carries(String note, String transcript) {
        String raw = transcript == null ? "" : transcript.trim();
        return note != null && !raw.isEmpty() && note.contains(MARKER + raw);
    }
}
