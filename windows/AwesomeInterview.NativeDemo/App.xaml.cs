using System;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows;
using Velopack;

namespace AwesomeInterview.NativeDemo;

public partial class App : System.Windows.Application
{
    const int HwndBroadcast = 0xFFFF;
    static Mutex? instanceMutex;
    internal static readonly int ActivateMessage = RegisterWindowMessage("AwesomeSchedule.NativeDemo.Activate");

    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    static extern int RegisterWindowMessage(string message);

    [DllImport("user32.dll")]
    static extern bool PostMessage(nint hWnd, int message, nint wParam, nint lParam);

    [STAThread]
    public static void Main()
    {
        VelopackApp.Build().SetAutoApplyOnStartup(false).Run();
        var app = new App();
        app.InitializeComponent();
        app.Run();
    }

    protected override void OnStartup(StartupEventArgs e)
    {
        bool created;
        using var mutex = new Mutex(true, @"Local\AwesomeSchedule.NativeDemo", out created);
        if (!created)
        {
            // The first instance may still be creating its window; retry briefly.
            for (int attempt = 0; attempt < 8; attempt++)
            {
                PostMessage(HwndBroadcast, ActivateMessage, 0, 0);
                Thread.Sleep(150);
            }
            Shutdown();
            return;
        }
        base.OnStartup(e);
        new MainWindow().Show();
    }
}
