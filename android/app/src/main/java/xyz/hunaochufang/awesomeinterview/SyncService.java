package xyz.hunaochufang.awesomeinterview;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;

/**
 * Keeps the one-minute resource sync alive while the app is in the background.
 * Android requires a foreground service for this cadence; a separate OS process
 * would split the encrypted cache and session state, so the service runs in the
 * app process and owns the timer.
 */
public final class SyncService extends Service {
    private static final String CHANNEL = "schedule-sync";
    private static final int NOTIFICATION_ID = 41;
    private static final long INTERVAL = 60_000L;

    private final Handler handler = new Handler(Looper.getMainLooper());
    private final Runnable tick = () -> {
        SyncBridge.tick();
        handler.postDelayed(this::scheduleNext, INTERVAL);
    };
    private boolean scheduled;

    static void start(Context context) {
        Intent intent = new Intent(context, SyncService.class);
        if (Build.VERSION.SDK_INT >= 26) context.startForegroundService(intent);
        else context.startService(intent);
    }

    static void stop(Context context) {
        context.stopService(new Intent(context, SyncService.class));
    }

    @Override public void onCreate() {
        super.onCreate();
        NotificationManager manager = getSystemService(NotificationManager.class);
        NotificationChannel channel = new NotificationChannel(CHANNEL, "日程同步",
                NotificationManager.IMPORTANCE_LOW);
        channel.setDescription("保持日程在后台每分钟同步");
        manager.createNotificationChannel(channel);
        PendingIntent open = PendingIntent.getActivity(this, 0,
                new Intent(this, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP),
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        Notification notification = new Notification.Builder(this, CHANNEL)
                .setSmallIcon(android.R.drawable.stat_notify_sync)
                .setContentTitle("Awesome Schedule")
                .setContentText("日程后台同步中 · 每分钟一次")
                .setContentIntent(open)
                .setOngoing(true)
                .build();
        if (Build.VERSION.SDK_INT >= 29) {
            startForeground(NOTIFICATION_ID, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
        } else {
            startForeground(NOTIFICATION_ID, notification);
        }
    }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        scheduleNext();
        return START_STICKY;
    }

    private void scheduleNext() {
        if (scheduled) return;
        scheduled = true;
        handler.postDelayed(() -> {
            scheduled = false;
            tick.run();
        }, INTERVAL);
    }

    @Override public void onDestroy() {
        handler.removeCallbacksAndMessages(null);
        scheduled = false;
        super.onDestroy();
    }

    @Override public IBinder onBind(Intent intent) {
        return null;
    }
}
