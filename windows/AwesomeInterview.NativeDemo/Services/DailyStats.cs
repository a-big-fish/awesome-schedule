using System.Collections.Generic;

namespace AwesomeInterview.NativeDemo.Data;

// Mirrors GET /api/mobile/v1/stats/daily?days=30. The server returns days oldest-first
// in the account timezone; every field is optional on the wire so an older server or a
// partial response still renders an empty chart instead of failing the page.
public sealed record DailyStats
{
    public string Timezone { get; init; } = "Asia/Shanghai";
    public DailyStatsRange Range { get; init; } = new();
    public List<DailyStatsDay> Days { get; init; } = new();
    public DailyStatsTotals Totals { get; init; } = new();
}

public sealed record DailyStatsRange
{
    public int Days { get; init; }
    public string? Start { get; init; }
    public string? End { get; init; }
}

public sealed record DailyStatsDay
{
    public string Date { get; init; } = "";
    public int Completed { get; init; }
    public int Unfinished { get; init; }
    public int Expired { get; init; }
    public int Created { get; init; }
}

public sealed record DailyStatsTotals
{
    public int Completed { get; init; }
    public int Unfinished { get; init; }
    public int Expired { get; init; }
    public int Created { get; init; }
}
