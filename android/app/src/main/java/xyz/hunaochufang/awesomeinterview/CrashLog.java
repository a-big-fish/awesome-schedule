package xyz.hunaochufang.awesomeinterview;

import android.content.Context;
import android.util.Log;

import java.io.File;
import java.io.FileOutputStream;
import java.io.OutputStreamWriter;
import java.io.Writer;
import java.nio.charset.StandardCharsets;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

/** Appends uncaught exceptions to a local file so a crash stays diagnosable after the fact. */
final class CrashLog {
    private static final String TAG = "CrashLog";

    private CrashLog() { }

    static void install(Context context) {
        Context app = context.getApplicationContext();
        Thread.UncaughtExceptionHandler previous = Thread.getDefaultUncaughtExceptionHandler();
        Thread.setDefaultUncaughtExceptionHandler((thread, error) -> {
            write(app, thread, error);
            if (previous != null) {
                previous.uncaughtException(thread, error);
                return;
            }
            Log.e(TAG, "Uncaught exception on " + thread.getName(), error);
            android.os.Process.killProcess(android.os.Process.myPid());
            System.exit(10);
        });
    }

    private static void write(Context context, Thread thread, Throwable error) {
        try {
            File directory = context.getFilesDir();
            if (directory == null || !directory.isDirectory()) return;
            Date now = new Date();
            File target = new File(directory,
                    "crash-" + new SimpleDateFormat("yyyyMMdd-HHmmss", Locale.US).format(now) + ".txt");
            try (Writer writer = new OutputStreamWriter(new FileOutputStream(target, true),
                    StandardCharsets.UTF_8)) {
                writer.write("time=" + new SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.US).format(now) + "\n");
                writer.write("thread=" + thread.getName() + "\n");
                writer.write(Log.getStackTraceString(error));
                writer.write("\n");
            }
        } catch (Throwable ignored) {
            // Writing the log must never replace the original crash.
        }
    }
}
