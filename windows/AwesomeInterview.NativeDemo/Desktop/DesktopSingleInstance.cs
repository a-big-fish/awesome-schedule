using System;
using System.Diagnostics;
using System.IO;
using System.IO.Pipes;
using System.Runtime.InteropServices;
using System.Threading;
using System.Threading.Tasks;
using Microsoft.Win32.SafeHandles;

namespace AwesomeInterview.NativeDemo;

internal sealed class DesktopSingleInstance(Mutex mutex, string pipeName) : IDisposable
{
    const string AppName = "AwesomeSchedule.NativeDemo";
    const byte Activate = 1;

    // Older shortcuts still send the registered message when they find the existing mutex.
    internal static readonly int LegacyActivateMessage = RegisterWindowMessage("AwesomeSchedule.NativeDemo.Activate");

    internal static DesktopSingleInstance? StartOrActivate(string appName = AppName)
    {
        using var process = Process.GetCurrentProcess();
        string pipeName = $"{appName}.Activate.{process.SessionId}";
        var mutex = new Mutex(false, $@"Local\{appName}");
        if (TryTake(mutex))
            return new DesktopSingleInstance(mutex, pipeName);

        // Startup and shutdown can overlap a new launch. If the existing process goes away
        // before accepting the request, try to take over the lease.
        if (!TryNotify(pipeName) && TryTake(mutex))
            return new DesktopSingleInstance(mutex, pipeName);

        mutex.Dispose();
        return null;
    }

    static bool TryTake(Mutex mutex)
    {
        try { return mutex.WaitOne(0); }
        catch (AbandonedMutexException) { return true; }
    }

    static bool TryNotify(string pipeName)
    {
        try
        {
            using var client = new NamedPipeClientStream(".", pipeName, PipeDirection.Out, PipeOptions.CurrentUserOnly);
            client.Connect(3000);
            if (GetNamedPipeServerProcessId(client.SafePipeHandle, out var processId))
                AllowSetForegroundWindow(processId);
            client.WriteByte(Activate);
            return true;
        }
        catch (Exception error) when (error is IOException or TimeoutException or UnauthorizedAccessException)
        {
            return false;
        }
    }

    internal async Task ListenAsync(Action restore, CancellationToken stopping)
    {
        using var server = new NamedPipeServerStream(pipeName, PipeDirection.In, 1, PipeTransmissionMode.Byte,
            PipeOptions.Asynchronous | PipeOptions.CurrentUserOnly | PipeOptions.FirstPipeInstance);
        var command = new byte[1];
        try
        {
            while (true)
            {
                await server.WaitForConnectionAsync(stopping).ConfigureAwait(false);
                try
                {
                    using var request = CancellationTokenSource.CreateLinkedTokenSource(stopping);
                    request.CancelAfter(TimeSpan.FromSeconds(1));
                    if (await server.ReadAsync(command, request.Token).ConfigureAwait(false) == 1 &&
                        command[0] == Activate && !stopping.IsCancellationRequested)
                        restore();
                }
                catch (OperationCanceledException) when (!stopping.IsCancellationRequested) { }
                catch (IOException) { }
                finally { server.Disconnect(); }
            }
        }
        catch (OperationCanceledException) when (stopping.IsCancellationRequested) { }
    }

    public void Dispose()
    {
        mutex.ReleaseMutex();
        mutex.Dispose();
    }

    [DllImport("kernel32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    static extern bool GetNamedPipeServerProcessId(SafePipeHandle pipe, out uint processId);

    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    static extern int RegisterWindowMessage(string message);

    [DllImport("user32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    static extern bool AllowSetForegroundWindow(uint processId);
}
