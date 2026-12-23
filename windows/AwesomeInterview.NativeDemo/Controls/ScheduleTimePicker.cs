using System;
using System.Collections.Generic;
using System.Windows;
using AwesomeInterview.NativeDemo.Data;

namespace AwesomeInterview.NativeDemo;

internal sealed class ScheduleTimePicker(Window owner, WorkspaceProfile accountProfile,
    Func<IReadOnlyList<EventData>>? events = null)
{
    internal IReadOnlyList<EventData> Events() => events?.Invoke()
        ?? (owner is MainWindow main ? main.Repository.Current?.Events ?? new List<EventData>() : Array.Empty<EventData>());

    // Callers that only need a date keep the original argument list. Repeat tasks pass
    // timeOnly so the date stays on the series start day and the calendar is hidden.
    internal ScheduleTimePickerView CreateView(string caption, DateTime initial, bool end, string timezone,
        bool preciseInitially = false, bool timeOnly = false, DateTime? fixedDate = null) =>
        new(owner, accountProfile, Events(), caption, initial, end, timezone, preciseInitially, timeOnly, fixedDate);

    internal ScheduleTimeChoice? Pick(string caption, DateTime initial, bool end, string timezone,
        bool preciseInitially = false, Window? dialogOwner = null, bool timeOnly = false, DateTime? fixedDate = null) =>
        CreateView(caption, initial, end, timezone, preciseInitially, timeOnly, fixedDate).ShowDialog(dialogOwner);
}
