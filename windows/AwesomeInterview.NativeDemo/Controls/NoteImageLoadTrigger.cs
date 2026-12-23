using System;
using System.Threading.Tasks;
using System.Windows;

namespace AwesomeInterview.NativeDemo;

// Note images must start loading as soon as their host is ready. The full note window is
// shown after its content is built, so it only fires Loaded later. The docked quick-detail
// panel reuses the already loaded main window, whose Loaded event has already fired, so
// waiting for Loaded there would leave every image stuck on "正在加载图片…".
internal static class NoteImageLoadTrigger
{
    internal static void WhenLoaded(Window dialog, Func<Task> start)
    {
        if (dialog.IsLoaded)
        {
            _ = start();
            return;
        }

        void OnLoaded(object sender, RoutedEventArgs args)
        {
            dialog.Loaded -= OnLoaded;
            _ = start();
        }
        dialog.Loaded += OnLoaded;
    }
}
