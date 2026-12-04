using System.Diagnostics;
using System.IO;
using AwesomeInterview.NativeDemo;

internal static class DesktopSingleInstanceChecks
{
    const string WorkerArgument = "--single-instance-check";

    internal static int RunWorker(string name, string role)
    {
        using var instance = DesktopSingleInstance.StartOrActivate(name);
        if (role == "launch")
        {
            Console.WriteLine(instance == null ? "forwarded" : "primary");
            return 0;
        }

        if (instance == null)
            return 1;
        Console.WriteLine("ready");
        // Hold the lease before the listener starts, as during cold startup.
        Thread.Sleep(750);
        using var stopping = new CancellationTokenSource();
        var listener = instance.ListenAsync(() => Console.WriteLine($"active:{Environment.ProcessId}"), stopping.Token);
        Console.ReadLine();
        stopping.Cancel();
        listener.GetAwaiter().GetResult();
        return 0;
    }

    internal static async Task RunAsync(Action<bool, string> check)
    {
        string name = $"AwesomeSchedule.NativeChecks.{Guid.NewGuid():N}";
        using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(20));
        var cancellation = timeout.Token;
        using var primary = Start(name, "listen");
        try
        {
            check(await primary.StandardOutput.ReadLineAsync(cancellation) == "ready", "first process acquires the desktop startup lease");
            var launches = Enumerable.Range(0, 3).Select(_ => LaunchAsync(name, cancellation)).ToArray();
            var results = await Task.WhenAll(launches);
            check(results.All(result => result == "forwarded"), "concurrent launches exit without creating a second desktop instance");
            for (int index = 0; index < results.Length; index++)
                check(await primary.StandardOutput.ReadLineAsync(cancellation) == $"active:{primary.Id}",
                    "repeat launch activation reaches the original desktop process");

            await primary.StandardInput.WriteLineAsync("exit");
            await primary.WaitForExitAsync(cancellation);
            check(primary.ExitCode == 0 && await LaunchAsync(name, cancellation) == "primary",
                "a clean tray exit releases the lease for the next launch");
        }
        finally
        {
            if (!primary.HasExited) primary.Kill();
        }
    }

    static async Task<string?> LaunchAsync(string name, CancellationToken cancellation)
    {
        using var launch = Start(name, "launch");
        try
        {
            string? output = await launch.StandardOutput.ReadLineAsync(cancellation);
            await launch.WaitForExitAsync(cancellation);
            return launch.ExitCode == 0 ? output : $"exit:{launch.ExitCode}";
        }
        finally
        {
            if (!launch.HasExited) launch.Kill();
        }
    }

    static Process Start(string name, string role)
    {
        var executable = Environment.ProcessPath ?? throw new InvalidOperationException("Test host is unavailable.");
        var start = new ProcessStartInfo(executable)
        {
            UseShellExecute = false,
            CreateNoWindow = true,
            RedirectStandardInput = true,
            RedirectStandardOutput = true
        };
        if (Path.GetFileNameWithoutExtension(executable).Equals("dotnet", StringComparison.OrdinalIgnoreCase))
            start.ArgumentList.Add(typeof(DesktopSingleInstanceChecks).Assembly.Location);
        start.ArgumentList.Add(WorkerArgument);
        start.ArgumentList.Add(name);
        start.ArgumentList.Add(role);
        return Process.Start(start) ?? throw new InvalidOperationException("Native fixture process did not start.");
    }
}
