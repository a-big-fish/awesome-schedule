package xyz.hunaochufang.awesomeinterview;

import android.app.Application;

/** Process entry point; installs the local crash log before any activity starts. */
public final class AwesomeApplication extends Application {
    @Override public void onCreate() {
        super.onCreate();
        CrashLog.install(this);
    }
}
