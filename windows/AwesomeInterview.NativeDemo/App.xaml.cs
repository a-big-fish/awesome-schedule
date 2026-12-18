using System;
using System.Threading;
using System.Windows;
using System.Windows.Threading;
using System.Diagnostics;
using AwesomeInterview.NativeDemo.Data;
using Velopack;

namespace AwesomeInterview.NativeDemo;

public partial class App : System.Windows.Application
{
    static long startupTimestamp;
    static int fatalLogged;

    [STAThread]
    public static void Main()
    {
        startupTimestamp = Stopwatch.GetTimestamp();
        VelopackApp.Build().SetAutoApplyOnStartup(false).Run();
        WindowsToast.Initialize();

        // The lease must outlive the window, including the time it spends hidden in the tray.
        using var instance = DesktopSingleInstance.StartOrActivate();
        if (instance == null)
            return;

        WindowsDiagnostics.Start();
        AppDomain.CurrentDomain.UnhandledException += (_, e) =>
        {
            if (e.ExceptionObject is Exception error) LogFatal(error);
            WindowsDiagnostics.Stop();
        };
        var app = new App();
        app.DispatcherUnhandledException += (_, e) => LogFatal(e.Exception);
        app.InitializeComponent();
        using var stopping = new CancellationTokenSource();
        var listener = instance.ListenAsync(() =>
        {
            app.Dispatcher.BeginInvoke(DispatcherPriority.Background, new Action(() =>
            {
                if (app.MainWindow is MainWindow window && !app.Dispatcher.HasShutdownStarted)
                    window.RestoreMain();
            }));
        }, stopping.Token);
        try { app.Run(); }
        finally
        {
            stopping.Cancel();
            try { listener.GetAwaiter().GetResult(); }
            finally { WindowsDiagnostics.Stop(); }
        }
    }

    static void LogFatal(Exception error)
    {
        if (Interlocked.Exchange(ref fatalLogged, 1) == 0)
            WindowsDiagnostics.Record("windows_startup", "app_error", 0, 0, error: error);
    }

    protected override void OnStartup(StartupEventArgs e)
    {
        base.OnStartup(e);
        var window = new MainWindow();
        MainWindow = window;
        window.ContentRendered += FirstFrame;
        void FirstFrame(object? sender, EventArgs args)
        {
            window.ContentRendered -= FirstFrame;
            window.RecordStartup(Stopwatch.GetElapsedTime(startupTimestamp).TotalMilliseconds);
        }
        window.Show();
    }
}
