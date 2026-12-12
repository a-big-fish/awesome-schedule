using AwesomeInterview.NativeDemo.Data;
using System.IO;

internal static class BaguDeckChecks
{
    internal static async Task RunAsync(Action<bool, string> check)
    {
        var now = DateTimeOffset.Parse("2026-12-12T08:00:00+08:00");
        var response = Wire.Read<BaguPage>("""
            {"cards":[{"card_id":"tree","question":"AVL","technology":"algorithm","topic":"data_structure",
            "review":{"review_count":2,"next_review_at":"2026-12-12T08:00:00+08:00","interval_days":3,"ease":2.5}}],
            "has_more":true}
            """);
        var tree = response.Cards.Single();
        var future = tree with { CardId = "later", Review = tree.Review! with { NextReviewAt = now.AddMinutes(1) } };
        var fresh = tree with { CardId = "new", Review = null };
        check(response.HasMore && tree.Labels == "数据结构" && tree.Review?.NextReviewAt == now,
            "native Bagu contract reads taxonomy and scheduled review");
        check(BaguDeck.CachedOrder([tree, future, fresh], BaguMode.Due, now).SequenceEqual([tree]),
            "cached due view includes only reviewed cards due now");
        var deck = new List<BaguCard> { tree };
        BaguDeck.Append(deck, [tree, future, future, fresh]);
        check(deck.SequenceEqual([tree, future, fresh]) &&
            BaguDeck.Path(BaguMode.Due, 42, 20).Contains("offset=20&seed=42&review_due=true"),
            "Bagu paging keeps one seed and de-duplicates card IDs");

        var directory = Path.Combine(Path.GetTempPath(), "windows-bagu-check-" + Guid.NewGuid().ToString("N"));
        try
        {
            var cache = new AccountCache(directory);
            await cache.SaveBaguAsync("https://example.test/", "a", BaguMode.Browse, [tree], () => true);
            await cache.SaveBaguAsync("https://example.test/", "a", BaguMode.Browse, [fresh], () => false);
            check((await cache.ReadBaguAsync("https://example.test/", "a", BaguMode.Browse))?.Single().CardId == "tree" &&
                await cache.ReadBaguAsync("https://example.test/", "b", BaguMode.Browse) == null &&
                await cache.ReadBaguAsync("https://example.test/", "a", BaguMode.Due) == null,
                "account-scoped Bagu cache ignores a stale response and isolates modes");
            cache.Forget("https://example.test/", "a");
            check(await cache.ReadBaguAsync("https://example.test/", "a", BaguMode.Browse) == null,
                "explicit sign-out removes private Bagu cache");
        }
        finally
        {
            foreach (var file in Directory.GetFiles(directory)) File.Delete(file);
            Directory.Delete(directory);
        }
    }
}
