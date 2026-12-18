using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Security;
using System.Windows.Threading;
using AwesomeInterview.NativeDemo.Data;
using Windows.Data.Xml.Dom;
using Windows.UI.Notifications;

namespace AwesomeInterview.NativeDemo;

/// <summary>
/// Native Windows toast notifications with snooze actions. The installed app's
/// Start Menu shortcut carries the Velopack AUMID, so the shell accepts toasts
/// from this unpackaged process. Development builds without that shortcut fall
/// back to the tray balloon in <see cref="DesktopReminders"/>.
/// </summary>
internal sealed class WindowsToast
{
    const string Aumid = "velopack.AwesomeInterviewWindows";
    readonly List<ToastNotification> live = new();
    readonly DispatcherTimer cleanup = new() { Interval = TimeSpan.FromMinutes(1) };

    [DllImport("shell32.dll", CharSet = CharSet.Unicode)]
    static extern int SetCurrentProcessExplicitAppUserModelID(string appId);

    /// <summary>Must run before the first window is created for the shell to accept toasts.</summary>
    internal static void Initialize()
    {
        try { SetCurrentProcessExplicitAppUserModelID(Aumid); } catch { }
    }

    internal WindowsToast()
    {
        cleanup.Tick += (_, _) =>
        {
            var now = DateTimeOffset.Now;
            live.RemoveAll(toast => toast.ExpirationTime is { } expires && expires < now);
        };
        cleanup.Start();
    }

    internal bool TryShow(string title, string body, Action<string> onAction)
    {
        try
        {
            var xml = new XmlDocument();
            xml.LoadXml(
                "<toast>" +
                "<visual><binding template=\"ToastGeneric\">" +
                $"<text>{SecurityElement.Escape(title)}</text>" +
                $"<text>{SecurityElement.Escape(body)}</text>" +
                "</binding></visual>" +
                "<actions>" +
                "<action content=\"延后 1 分钟\" arguments=\"snooze:1\"/>" +
                "<action content=\"延后 5 分钟\" arguments=\"snooze:5\"/>" +
                "<action content=\"延后 15 分钟\" arguments=\"snooze:15\"/>" +
                "</actions>" +
                "</toast>");
            var toast = new ToastNotification(xml) { ExpirationTime = DateTimeOffset.Now.AddMinutes(30) };
            toast.Activated += (_, args) =>
                onAction(args is ToastActivatedEventArgs activated ? activated.Arguments ?? "" : "");
            var notifier = ToastNotificationManager.CreateToastNotifier(Aumid);
            if (notifier.Setting != NotificationSetting.Enabled)
            {
                WindowsDiagnostics.Record("windows_toast", "show", 0, 0,
                    error: new InvalidOperationException("通知设置不可用: " + notifier.Setting));
                return false;
            }
            notifier.Show(toast);
            live.Add(toast);
            return true;
        }
        catch (Exception error)
        {
            WindowsDiagnostics.Record("windows_toast", "show", 0, 0, error: error);
            return false;
        }
    }
}
