using System;
using System.Collections.Generic;
using System.Linq;

namespace AwesomeInterview.NativeDemo.Data;

internal enum BaguMode { Browse, Due, Favorites }

internal sealed record BaguAnswerPoint(string Text, bool Required);
internal sealed record BaguReview(int ReviewCount, DateTimeOffset? NextReviewAt, int IntervalDays, double Ease);
internal sealed record BaguCard(
    string CardId, string Question, string? Domain, string? Technology, string? Topic, string? Subtopic,
    string? Difficulty, BaguAnswerPoint[] AnswerPoints, string? ReferenceAnswer,
    string[] CommonMistakes, string[] FollowUpTopics, bool Marked, string? Note, BaguReview? Review)
{
    internal string Labels => string.Join(" · ", new[] { Technology, Topic, Subtopic, Domain }
        .Where(label => !string.IsNullOrWhiteSpace(label)).Select(Label).Distinct()
        .Where(label => label is not ("" or "八股" or "算法")));

    static string Label(string? value) => value switch
    {
        "java" => "Java", "cpp" => "C++", "python" => "Python", "golang" => "Go",
        "mysql" => "MySQL", "redis" => "Redis", "postgresql" => "PostgreSQL",
        "data_structure" => "数据结构", "language" => "编程语言", "language_basics" => "语言基础",
        "java_tricks" or "java_tips" => "Java 技巧", "cpp_tricks" or "cpp_tips" => "C++ 技巧",
        "standard_library" => "标准库", "templates" => "模板", "memory_management" => "内存管理",
        "concurrency" => "并发", "index" => "索引", "database" => "数据库",
        "computer_network" or "network" => "网络", "operating_system" => "操作系统",
        "bagu" or "fundamentals" => "八股", "general" or "other" => "", "algorithm" or "algorithms" => "算法",
        _ => value?.Replace('_', ' ') ?? ""
    };
}

internal sealed record BaguPage(BaguCard[] Cards, bool HasMore);
internal sealed record BaguFavoriteReceipt(string[] Applied);

internal static class BaguDeck
{
    internal const int PageSize = 20;
    internal const int CachedCards = 80;

    internal static string Path(BaguMode mode, int seed, int offset) =>
        $"api/mobile/v1/bagu/plaza?include_review=true&limit={PageSize}&offset={offset}&seed={seed}" +
        (mode switch { BaguMode.Due => "&review_due=true", BaguMode.Favorites => "&marked_only=true", _ => "" });

    internal static List<BaguCard> CachedOrder(IEnumerable<BaguCard> cards, BaguMode mode, DateTimeOffset now)
    {
        var eligible = cards.Where(card => mode != BaguMode.Due ||
            card.Review?.NextReviewAt is { } next && next <= now).ToArray();
        if (mode == BaguMode.Browse) Random.Shared.Shuffle(eligible.AsSpan());
        return eligible.ToList();
    }

    internal static void Append(List<BaguCard> deck, IEnumerable<BaguCard> page)
    {
        var known = deck.Select(card => card.CardId).ToHashSet(StringComparer.Ordinal);
        deck.AddRange(page.Where(card => known.Add(card.CardId)));
    }
}
