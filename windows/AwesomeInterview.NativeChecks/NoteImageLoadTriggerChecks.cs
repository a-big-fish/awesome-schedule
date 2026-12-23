using System;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using AwesomeInterview.NativeDemo;

internal static class NoteImageLoadTriggerChecks
{
    internal static void Run(Action<bool, string> check)
    {
        Exception? failure = null;
        var worker = new Thread(() =>
        {
            try
            {
                // The full note window is built before it is shown: the image must wait for Loaded.
                var pending = new Window { ShowInTaskbar = false, WindowStyle = WindowStyle.None, Width = 1, Height = 1 };
                int pendingStarts = 0;
                NoteImageLoadTrigger.WhenLoaded(pending, () => { pendingStarts++; return Task.CompletedTask; });
                check(pendingStarts == 0, "note image waits for an unloaded dialog to load");
                pending.RaiseEvent(new RoutedEventArgs(FrameworkElement.LoadedEvent));
                check(pendingStarts == 1, "note image starts when the dialog loads");
                pending.RaiseEvent(new RoutedEventArgs(FrameworkElement.LoadedEvent));
                check(pendingStarts == 1, "note image starts only once per image");

                // The quick-detail panel reuses the already loaded main window: no Loaded event will come.
                var loaded = new Window
                {
                    ShowInTaskbar = false, WindowStyle = WindowStyle.None, Width = 1, Height = 1,
                    Left = -10000, Top = -10000, ShowActivated = false
                };
                loaded.Show();
                check(loaded.IsLoaded, "offscreen dialog reports loaded after Show");
                int loadedStarts = 0;
                NoteImageLoadTrigger.WhenLoaded(loaded, () => { loadedStarts++; return Task.CompletedTask; });
                check(loadedStarts == 1, "note image starts immediately on an already loaded dialog");
                loaded.Close();
            }
            catch (Exception error) { failure = error; }
        });
        worker.SetApartmentState(ApartmentState.STA);
        worker.Start();
        if (!worker.Join(TimeSpan.FromSeconds(10))) throw new TimeoutException("note image load trigger check timed out");
        if (failure != null) throw new InvalidOperationException("note image load trigger check failed", failure);
    }
}
