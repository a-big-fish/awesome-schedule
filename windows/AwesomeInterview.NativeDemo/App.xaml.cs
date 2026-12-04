using System;
using System.Threading;
using System.Windows;
using System.Windows.Threading;
using Velopack;

namespace AwesomeInterview.NativeDemo;

public partial class App : System.Windows.Application
{
    [STAThread]
    public static void Main()
    {
        VelopackApp.Build().SetAutoApplyOnStartup(false).Run();

        // The lease must outlive the window, including the time it spends hidden in the tray.
        using var instance = DesktopSingleInstance.StartOrActivate();
        if (instance == null)
            return;

        var app = new App();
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
            listener.GetAwaiter().GetResult();
        }
    }

    protected override void OnStartup(StartupEventArgs e)
    {
        base.OnStartup(e);
        var window = new MainWindow();
        MainWindow = window;
        window.Show();
    }
}
