package xyz.hunaochufang.awesomeinterview;

import android.app.job.JobInfo;
import android.app.job.JobParameters;
import android.app.job.JobScheduler;
import android.app.job.JobService;
import android.content.ComponentName;
import android.content.Context;

/**
 * Quiet background sync. Android's foreground service would need a permanent
 * notification, so this JobScheduler job runs without one; the OS may batch or
 * delay it instead of guaranteeing exactly 60 seconds.
 */
public final class SyncJobService extends JobService {
    private static final int JOB_ID = 42;
    private static final long INTERVAL = 60_000L;

    static boolean schedule(Context context) {
        try {
            JobScheduler scheduler = (JobScheduler) context.getSystemService(Context.JOB_SCHEDULER_SERVICE);
            if (scheduler == null) return false;
            JobInfo job = new JobInfo.Builder(JOB_ID, new ComponentName(context, SyncJobService.class))
                    .setMinimumLatency(INTERVAL)
                    .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
                    .setPersisted(true)
                    .build();
            scheduler.schedule(job);
            return true;
        } catch (RuntimeException error) {
            android.util.Log.w("SyncJobService", "Could not schedule the background sync job", error);
            return false;
        }
    }

    static void cancel(Context context) {
        JobScheduler scheduler = (JobScheduler) context.getSystemService(Context.JOB_SCHEDULER_SERVICE);
        scheduler.cancel(JOB_ID);
    }

    @Override public boolean onStartJob(JobParameters params) {
        SyncBridge.tick();
        schedule(this);
        // Keep the job alive briefly so the executor can finish its request.
        new android.os.Handler(android.os.Looper.getMainLooper())
                .postDelayed(() -> jobFinished(params, false), 5_000L);
        return true;
    }

    @Override public boolean onStopJob(JobParameters params) {
        return true;
    }
}
