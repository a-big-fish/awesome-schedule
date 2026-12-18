using System.Threading;

namespace AwesomeInterview.NativeDemo.Data;

// Process-wide network gate for the pure offline switch. It is the last line of defense:
// every background path checks the repository's own OfflineMode first, while this gate also
// stops direct NativeApi/update/telemetry calls made by UI pages that were not wired yet.
internal static class OfflineNetwork
{
    const string OfflineFailureMessage = "纯离线模式已开启，不会连接网络。";
    static readonly object gate = new();
    static CancellationTokenSource offlineSignal = new();
    static int state;

    public static bool IsOffline
    {
        get => Volatile.Read(ref state) != 0;
        private set
        {
            CancellationTokenSource? changed = null;
            lock (gate)
            {
                bool next = value;
                if ((Volatile.Read(ref state) != 0) == next) return;
                Volatile.Write(ref state, next ? 1 : 0);
                if (next) changed = offlineSignal;
                else offlineSignal = new CancellationTokenSource();
            }
            // Cancelling outside the lock lets long-lived readers (SSE) stop without a network
            // round trip; the next online session receives a fresh, uncancelled token.
            changed?.Cancel();
        }
    }

    public static void Set(bool offline) => IsOffline = offline;

    internal static CancellationToken OfflineToken
    {
        get { lock (gate) return offlineSignal.Token; }
    }

    internal static ApiFailure Failure() => new(503, OfflineFailureMessage);
}
