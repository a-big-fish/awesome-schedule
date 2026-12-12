using System;
using System.Collections.Generic;
using System.Linq;
using System.Net.Http;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using AwesomeInterview.NativeDemo.Data;
using static AwesomeInterview.NativeDemo.WorkspaceControls;

namespace AwesomeInterview.NativeDemo;

internal sealed class BaguWorkspace(MainWindow shell) : WorkspacePage(shell)
{
    sealed class Deck(NativeApi api, string owner, BaguMode mode)
    {
        internal NativeApi Api { get; } = api;
        internal string Owner { get; } = owner;
        internal BaguMode Mode { get; } = mode;
        internal int Seed { get; } = Random.Shared.Next();
        internal List<BaguCard> Cards { get; } = [];
        internal List<BaguCard> ServerCards { get; } = [];
        internal bool Loading, Fresh, HasMore, Failed, Revealed, Interacted;
        internal int Offset, Index;
        internal string Message = "";
        internal BaguCard? Current => Index < Cards.Count ? Cards[Index] : null;
    }

    Deck? active;
    bool writing;
    bool connected;
    StackPanel card = null!;
    TextBlock feedback = null!;
    ScrollViewer reader = null!;
    Button previous = null!, next = null!, reveal = null!, favorite = null!;
    WrapPanel ratings = null!;
    readonly Dictionary<BaguMode, Button> tabs = [];

    internal void ShowBagu()
    {
        Begin(PageRoute.Bagu, "八股广场", "八股广场", "抽卡自测，按记忆程度安排下次复习");
        if (NeedAccount() || Repository.Api == null) { active = null; return; }
        var frame = new StackPanel { MaxWidth = 760 };
        Content.Children.Add(frame);

        var modes = new WrapPanel { Margin = new(0, 0, 0, 10) };
        tabs.Clear();
        AddMode(BaguMode.Browse, "随机刷题");
        AddMode(BaguMode.Due, "到期复习");
        AddMode(BaguMode.Favorites, "我的收藏");
        frame.Children.Add(modes);

        feedback = Text("", 13, "#52647D", new(0, 0, 0, 10));
        System.Windows.Automation.AutomationProperties.SetLiveSetting(feedback,
            System.Windows.Automation.AutomationLiveSetting.Polite);
        frame.Children.Add(feedback);

        card = new StackPanel();
        reader = new ScrollViewer
        {
            Content = card, MinHeight = 235, MaxHeight = 385,
            VerticalScrollBarVisibility = ScrollBarVisibility.Auto,
            HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled,
            Padding = new(0, 0, 8, 0)
        };
        frame.Children.Add(Surface(reader));

        var actions = new WrapPanel { Margin = new(0, 0, 0, 6) };
        previous = Button("上一张", () => Step(-1));
        reveal = Button("显示答案", () =>
        {
            if (active is not { Current: not null } deck) return;
            deck.Interacted = true;
            deck.Revealed = !deck.Revealed;
            Render();
        });
        reveal.Background = Brush("#285DDD");
        reveal.Foreground = Brushes.White;
        reveal.BorderBrush = reveal.Background;
        next = Button("下一张", () => Step(1));
        favorite = Button("收藏", () => Run(ToggleFavoriteAsync));
        foreach (var action in new[] { previous, reveal, next, favorite }) actions.Children.Add(action);
        frame.Children.Add(actions);

        ratings = new WrapPanel();
        foreach (var (label, value) in new[] { ("忘记了", "again"), ("吃力", "hard"), ("记住了", "good"), ("很熟悉", "easy") })
            ratings.Children.Add(Button(label, () => Run(() => RateAsync(value))));
        frame.Children.Add(ratings);
        OpenMode(BaguMode.Browse);
        return;

        void AddMode(BaguMode mode, string title)
        {
            var button = Button(title, () => OpenMode(mode));
            tabs.Add(mode, button);
            modes.Children.Add(button);
        }
    }

    bool Current(Deck deck) => Route == PageRoute.Bagu && ReferenceEquals(active, deck) &&
        Repository.Api == deck.Api && Repository.Current?.UserId == deck.Owner;

    bool Authenticated(Deck deck) => Current(deck) && deck.Api.Session?.UserId == deck.Owner &&
        !Repository.RequiresSignIn;

    internal void OnAccountChanged()
    {
        if (active is not { } current ? Repository.Current != null : !Current(current))
        {
            ShowBagu();
            return;
        }
        if (active is not { } deck) return;
        bool resumed = !connected && Authenticated(deck) && Repository.Online;
        connected = Authenticated(deck) && Repository.Online;
        if (resumed && !deck.Loading && !writing) Run(() => FetchAsync(deck, append: false));
        else if (!connected) Render();
    }

    void OpenMode(BaguMode mode)
    {
        if (Repository.Api is not { } api || Repository.Current is not { } snapshot) return;
        var deck = new Deck(api, snapshot.UserId, mode) { Loading = true };
        active = deck;
        connected = Authenticated(deck) && Repository.Online;
        Render();
        Run(async () =>
        {
            try
            {
                var cached = await Repository.BaguCache.ReadBaguAsync(api.Server.AbsoluteUri, deck.Owner, mode);
                if (!Current(deck)) return;
                deck.Cards.AddRange(BaguDeck.CachedOrder(cached ?? [], mode, DateTimeOffset.Now));
            }
            catch (Exception error) when (WorkspaceRepository.Expected(error)) { }
            if (!Current(deck)) return;
            deck.Loading = false;
            Render();
            await FetchAsync(deck, append: false);
        });
    }

    void Step(int direction)
    {
        if (active is not { } deck || writing) return;
        int target = deck.Index + direction;
        if (target >= 0 && target < deck.Cards.Count)
        {
            deck.Interacted = true;
            deck.Index = target;
            deck.Revealed = false;
            Render();
        }
        else if (direction > 0 && !deck.Loading)
            Run(() => FetchAsync(deck, append: deck.Fresh && deck.HasMore));
    }

    async Task FetchAsync(Deck deck, bool append)
    {
        if (!Current(deck) || deck.Loading || append && !deck.HasMore) return;
        if (!Authenticated(deck))
        {
            deck.Message = "离线或会话已过期，正在查看已下载题卡。";
            Render();
            return;
        }
        deck.Loading = true;
        deck.Failed = false;
        deck.Message = "";
        Render();
        try
        {
            int from = append ? deck.Offset : 0;
            var page = await deck.Api.GetAsync<BaguPage>(BaguDeck.Path(deck.Mode, deck.Seed, from));
            if (!Authenticated(deck)) return;
            if (page.Cards == null) throw new System.IO.InvalidDataException("题卡列表格式错误。");
            var prior = deck.Current;
            if (!append)
            {
                deck.Cards.Clear();
                deck.ServerCards.Clear();
            }
            BaguDeck.Append(deck.Cards, page.Cards);
            BaguDeck.Append(deck.ServerCards, page.Cards);
            deck.Offset = from + page.Cards.Length;
            deck.HasMore = page.HasMore && page.Cards.Length > 0;
            deck.Fresh = true;

            int previousIndex = prior == null ? -1 : deck.Cards.FindIndex(item => item.CardId == prior.CardId);
            if (!append && deck.Mode == BaguMode.Browse && deck.Interacted && prior != null && previousIndex < 0)
            {
                deck.Cards.Insert(0, prior);
                previousIndex = 0;
            }
            deck.Index = append ? Math.Min(Math.Max(0, previousIndex + 1), Math.Max(0, deck.Cards.Count - 1))
                : deck.Interacted && previousIndex >= 0 ? previousIndex : 0;
            if (append || previousIndex != deck.Index) deck.Revealed = false;
            await SaveAsync(deck);
        }
        catch (Exception error) when (WorkspaceRepository.Expected(error))
        {
            deck.Failed = true;
            deck.Message = WorkspaceRepository.Explain(error);
        }
        finally
        {
            deck.Loading = false;
            if (Current(deck)) Render();
        }
    }

    Task SaveAsync(Deck deck) => Repository.BaguCache.SaveBaguAsync(deck.Api.Server.AbsoluteUri, deck.Owner,
        deck.Mode, deck.ServerCards.Take(BaguDeck.CachedCards).ToArray(),
        () => Current(deck));

    async Task RateAsync(string rating)
    {
        if (active is not { Current: { } item } deck || writing || deck.Loading || !Repository.Online || !Authenticated(deck)) return;
        await WriteAsync(deck, async () =>
        {
            var review = await deck.Api.WriteAsync<BaguReview>(HttpMethod.Post,
                $"api/mobile/v1/bagu/{Uri.EscapeDataString(item.CardId)}/review", new { rating });
            UpdateCard(deck, item with { Review = review }, keep: deck.Mode != BaguMode.Due);
            deck.Message = ReviewText(review);
        });
    }

    async Task ToggleFavoriteAsync()
    {
        if (active is not { Current: { } item } deck || writing || deck.Loading || !Repository.Online || !Authenticated(deck)) return;
        await WriteAsync(deck, async () =>
        {
            bool marked = !item.Marked;
            var reply = await deck.Api.WriteAsync<BaguFavoriteReceipt>(HttpMethod.Post,
                "api/mobile/v1/bagu/favorites/sync", new { changes = new[] { new { item.CardId, marked } } });
            if (!reply.Applied.Contains(item.CardId)) throw new ApiFailure(404, "这张卡片已下架。");
            UpdateCard(deck, item with { Marked = marked }, keep: deck.Mode != BaguMode.Favorites || marked);
            deck.Message = marked ? "已收藏" : "已取消收藏";
        });
    }

    async Task WriteAsync(Deck deck, Func<Task> write)
    {
        writing = true;
        deck.Message = "正在保存…";
        Render();
        try
        {
            await write();
            if (Current(deck)) await SaveAsync(deck);
        }
        catch (Exception error) when (WorkspaceRepository.Expected(error))
        {
            deck.Message = WorkspaceRepository.Explain(error);
        }
        finally
        {
            writing = false;
            if (active is { } visible && Current(visible))
            {
                Render();
                if (visible != deck && visible.Api == deck.Api && !visible.Loading)
                    Run(() => FetchAsync(visible, append: false));
            }
        }
    }

    static void UpdateCard(Deck deck, BaguCard updated, bool keep)
    {
        int cached = deck.ServerCards.FindIndex(item => item.CardId == updated.CardId);
        if (keep)
        {
            deck.Cards[deck.Index] = updated;
            if (cached >= 0) deck.ServerCards[cached] = updated;
            return;
        }
        deck.Cards.RemoveAt(deck.Index);
        if (cached >= 0)
        {
            deck.ServerCards.RemoveAt(cached);
            deck.Offset = Math.Max(0, deck.Offset - 1);
        }
        deck.Index = Math.Min(deck.Index, Math.Max(0, deck.Cards.Count - 1));
        deck.Revealed = false;
    }

    void Render()
    {
        if (active is not { } deck || !Current(deck)) return;
        var item = deck.Current;
        foreach (var (mode, button) in tabs)
        {
            button.Background = mode == deck.Mode ? Brush("#E9F0FF") : Brushes.White;
            button.Foreground = mode == deck.Mode ? Brush("#2357CE") : Brush("#192C46");
            button.IsEnabled = !writing && mode != deck.Mode;
        }
        bool atEnd = deck.Index + 1 >= deck.Cards.Count;
        bool writable = !writing && !deck.Loading && Repository.Online && Authenticated(deck);
        previous.IsEnabled = !writing && deck.Index > 0;
        reveal.IsEnabled = item != null && !writing;
        reveal.Content = deck.Revealed ? "回到题目" : "显示答案";
        favorite.Content = item?.Marked == true ? "取消收藏" : "收藏";
        favorite.IsEnabled = item != null && writable;
        ratings.Visibility = item != null && deck.Revealed ? Visibility.Visible : Visibility.Collapsed;
        ratings.IsEnabled = writable;
        next.Content = deck.Loading && atEnd ? "正在加载…" : deck.Failed && atEnd ? "重试"
            : item == null && !deck.HasMore ? "重新加载"
            : atEnd && deck.Fresh && !deck.HasMore ? "最后一张" : "下一张";
        next.IsEnabled = !writing && (!atEnd || !deck.Loading && Authenticated(deck) &&
            (!deck.Fresh || deck.HasMore || item == null));
        feedback.Text = deck.Message.Length > 0 ? deck.Message : deck.Loading
            ? (item == null ? "正在加载题卡…" : deck.Fresh ? "正在加载下一批…" : "已显示本机缓存，正在更新…")
            : deck.Fresh ? $"{(item == null ? 0 : deck.Index + 1)} / 已加载 {deck.Cards.Count} 张"
            : "本机缓存 · 联网后更新";

        // Paging and flipping are the only changes that need to reposition the answer reader.
        var renderKey = (item, deck.Revealed, deck.Mode, item == null && deck.Loading);
        if (Equals(reader.Tag, renderKey)) return;
        bool sameFace = reader.Tag is ValueTuple<BaguCard?, bool, BaguMode, bool> rendered &&
            item != null && rendered.Item1?.CardId == item.CardId && rendered.Item2 == deck.Revealed;
        reader.Tag = renderKey;
        if (!sameFace) reader.ScrollToTop();
        card.Children.Clear();
        if (item == null)
        {
            string empty = deck.Mode switch
            {
                BaguMode.Due => "暂无到期题卡",
                BaguMode.Favorites => "暂无收藏",
                _ => "暂无题卡"
            };
            card.Children.Add(Text(deck.Loading ? "正在准备题卡" : empty, 21));
            return;
        }
        string difficulty = item.Difficulty switch { "easy" => "简单", "medium" => "中等", "hard" => "困难", _ => "" };
        if (item.Labels.Length > 0) card.Children.Add(Text(item.Labels, 13, "#2357CE", new(0, 0, 0, 6)));
        if (difficulty.Length > 0) card.Children.Add(Text($"难度 {difficulty}", 12, "#64748B"));
        var title = Text(item.Question, deck.Revealed ? 18 : 25, margin: new(0, 14, 0, 14));
        title.FontWeight = FontWeights.SemiBold;
        card.Children.Add(title);
        if (item.Review is { } review) card.Children.Add(Text(ReviewText(review), 13, "#52647D"));
        if (!deck.Revealed) return;

        bool hasAnswer = (item.AnswerPoints?.Length ?? 0) > 0 || !string.IsNullOrWhiteSpace(item.ReferenceAnswer);
        if (!hasAnswer) card.Children.Add(Text("这张卡暂无参考答案。", 14, "#64748B"));
        AddSection("答案要点", item.AnswerPoints?.Select(point => (point.Required ? "必答  " : "补充  ") + point.Text));
        AddSection("参考答案", [item.ReferenceAnswer]);
        AddSection("常见错误", item.CommonMistakes);
        AddSection("可能追问", item.FollowUpTopics);
        AddSection("我的笔记", [item.Note]);
    }

    void AddSection(string title, IEnumerable<string?>? lines)
    {
        var values = lines?.Where(line => !string.IsNullOrWhiteSpace(line)).ToArray();
        if (values is not { Length: > 0 }) return;
        var heading = Text(title, 15, margin: new(0, 15, 0, 4));
        heading.FontWeight = FontWeights.SemiBold;
        card.Children.Add(heading);
        foreach (var line in values) card.Children.Add(Text(line!, 14, margin: new(0, 0, 0, 5)));
    }

    static string ReviewText(BaguReview review) => review.NextReviewAt is { } date
        ? $"已复习 {review.ReviewCount} 次 · 下次 {CalendarProjection.DisplayTime(date):MM-dd HH:mm} · 间隔 {review.IntervalDays} 天"
        : $"已复习 {review.ReviewCount} 次";
}
