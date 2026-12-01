package xyz.hunaochufang.awesomeinterview;

/** Connects the foreground sync service to the active activity's sync routine. */
final class SyncBridge {
    private static volatile Runnable task;

    private SyncBridge() { }

    static void set(Runnable syncTask) {
        task = syncTask;
    }

    static void clear() {
        task = null;
    }

    static void tick() {
        Runnable current = task;
        if (current == null) return;
        try {
            current.run();
        } catch (RuntimeException ignored) {
            // A destroyed activity or a transient UI race must not kill the service.
        }
    }
}
