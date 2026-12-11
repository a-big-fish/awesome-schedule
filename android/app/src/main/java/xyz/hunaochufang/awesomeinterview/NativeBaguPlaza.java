package xyz.hunaochufang.awesomeinterview;

import android.content.Context;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.text.InputFilter;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.View;
import android.view.animation.AccelerateInterpolator;
import android.view.animation.DecelerateInterpolator;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.InputMethodManager;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.HorizontalScrollView;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.time.OffsetDateTime;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.Locale;
import java.util.function.Consumer;

/**
 * 八股广场：一问一答的记忆卡片。
 *
 * <p>正面是问题和标签，轻点翻到反面看答案要点、参考答案、常见错误和追问方向。收藏与
 * 「记住了 / 没记住」都写回服务端；复习结果里的 review_count 与 next_review_at 先原样展示，
 * 为后续按艾宾浩斯遗忘曲线排期预留。
 */
final class NativeBaguPlaza extends LinearLayout {
    interface Actions {
        void list(String path, Consumer<JSONObject> success, Consumer<String> failure);

        void write(String method, String path, JSONObject body, Consumer<JSONObject> success,
                   Consumer<String> failure);
    }

    private static final int INK = 0xff17293d;
    private static final int MUTED = 0xff475d6c;
    private static final int TEAL = 0xff007a7f;
    private static final int TONAL = 0xffddf5f3;
    private static final int LINE = 0xffe0eaed;
    private static final int PALE = 0xffeef3f5;
    private static final int WHITE = 0xffffffff;
    private static final int WARN_BG = 0xfffff3dc;
    private static final int WARN_INK = 0xff8a5a00;
    private static final int PAGE = 20;
    private static final DateTimeFormatter REVIEW_TIME = DateTimeFormatter.ofPattern("M月d日 HH:mm");

    private final Actions actions;
    private LinearLayout chips;
    private EditText search;
    private final TextView banner, reviewHint;
    private final FrameLayout cardArea;
    private final FrameLayout card;
    private final LinearLayout front, back, status;
    private final LinearLayout pagerRow, reviewRow;
    private final Button previous, next, again, good;
    private final ArrayList<JSONObject> cards = new ArrayList<>();
    private final LinkedHashSet<String> technologies = new LinkedHashSet<>();
    private final java.util.HashMap<String, JSONObject> reviews = new java.util.HashMap<>();
    private String owner = "", technology = "", query = "", statusMessage = "";
    private int index, total, markedCount, generation;
    private boolean loading, loadingMore, failed, fallback, showingBack, flipping, marking, reviewing;

    NativeBaguPlaza(Context context, Actions actions) {
        super(context);
        this.actions = actions;
        setOrientation(VERTICAL);
        setBackgroundColor(0xfff8fbfc);

        addView(buildFilters(), new LayoutParams(-1, -2));
        banner = text("本机合成卡片 · 仅用于界面验收", 12, WARN_INK, false);
        banner.setBackgroundColor(WARN_BG);
        banner.setPadding(dp(16), dp(6), dp(16), dp(6));
        banner.setVisibility(GONE);
        addView(banner, new LayoutParams(-1, -2));

        cardArea = new FrameLayout(context);
        cardArea.setPadding(dp(16), dp(8), dp(16), dp(4));
        card = new FrameLayout(context);
        card.setBackground(surface());
        card.setElevation(dp(2));
        card.setCameraDistance(dp(8000));
        front = new LinearLayout(context);
        front.setOrientation(VERTICAL);
        front.setPadding(dp(20), dp(18), dp(20), dp(16));
        front.setClickable(true);
        front.setOnClickListener(view -> flip(true));
        back = new LinearLayout(context);
        back.setOrientation(VERTICAL);
        back.setPadding(dp(20), dp(18), dp(20), dp(8));
        back.setVisibility(GONE);
        card.addView(front, new FrameLayout.LayoutParams(-1, -1));
        card.addView(back, new FrameLayout.LayoutParams(-1, -1));
        cardArea.addView(card, new FrameLayout.LayoutParams(-1, -1));

        status = new LinearLayout(context);
        status.setOrientation(VERTICAL);
        status.setGravity(Gravity.CENTER);
        status.setPadding(dp(16), dp(16), dp(16), dp(16));
        cardArea.addView(status, new FrameLayout.LayoutParams(-1, -1));
        addView(cardArea, new LayoutParams(-1, 0, 1));

        pagerRow = new LinearLayout(context);
        pagerRow.setPadding(dp(16), dp(4), dp(16), 0);
        previous = button("‹ 上一张", NativeButtons.Role.OUTLINED);
        previous.setOnClickListener(view -> step(-1));
        next = button("下一张 ›", NativeButtons.Role.OUTLINED);
        next.setOnClickListener(view -> step(1));
        pagerRow.addView(previous, new LayoutParams(0, dp(48), 1));
        LayoutParams pagerGap = new LayoutParams(0, dp(48), 1);
        pagerGap.leftMargin = dp(10);
        pagerRow.addView(next, pagerGap);
        addView(pagerRow, new LayoutParams(-1, -2));

        reviewRow = new LinearLayout(context);
        reviewRow.setPadding(dp(16), dp(6), dp(16), dp(4));
        again = button("没记住", NativeButtons.Role.OUTLINED);
        again.setOnClickListener(view -> submitReview("again"));
        good = button("记住了", NativeButtons.Role.PRIMARY);
        good.setOnClickListener(view -> submitReview("good"));
        reviewRow.addView(again, new LayoutParams(0, dp(52), 1));
        LayoutParams gap = new LayoutParams(0, dp(52), 1);
        gap.leftMargin = dp(10);
        reviewRow.addView(good, gap);
        addView(reviewRow, new LayoutParams(-1, -2));

        reviewHint = text("", 12, MUTED, false);
        reviewHint.setGravity(Gravity.CENTER);
        reviewHint.setPadding(dp(16), 0, dp(16), dp(6));
        reviewHint.setVisibility(GONE);
        addView(reviewHint, new LayoutParams(-1, -2));

        render(false);
    }

    /** 进入八股广场时调用；已经加载过就保留当前卡片和筛选。 */
    void open() {
        if (cards.isEmpty() && !loading && !failed) load(0, false);
    }

    void setOwner(String account) {
        if (owner.equals(account)) return;
        owner = account;
        generation++;
        cards.clear();
        technologies.clear();
        reviews.clear();
        index = 0;
        total = 0;
        markedCount = 0;
        technology = "";
        query = "";
        loading = false;
        loadingMore = false;
        failed = false;
        fallback = false;
        showingBack = false;
        flipping = false;
        marking = false;
        reviewing = false;
        statusMessage = "";
        search.setText("");
        banner.setVisibility(GONE);
        card.setRotationY(0f);
        render(false);
    }

    /** 返回 true 表示这次返回只用来看正面，不再交给上层。 */
    boolean goBack() {
        if (!showingBack) return false;
        flip(false);
        return true;
    }

    // ---------------------------------------------------------------- 数据

    private void load(int offset, boolean append) {
        if (!append) {
            loading = true;
            failed = false;
            statusMessage = "";
        } else {
            loadingMore = true;
        }
        int request = ++generation;
        String path = new Uri.Builder().path(NativeWorkspace.API + "/bagu/plaza")
                .appendQueryParameter("q", query)
                .appendQueryParameter("technology", technology)
                .appendQueryParameter("limit", Integer.toString(PAGE))
                .appendQueryParameter("offset", Integer.toString(offset))
                .build().toString();
        if (!append) render(false);
        actions.list(path, page -> {
            if (request != generation) return;
            loading = false;
            loadingMore = false;
            ArrayList<JSONObject> received = new ArrayList<>();
            JSONArray list = page.optJSONArray("cards");
            for (int i = 0; list != null && i < list.length(); i++) {
                JSONObject item = list.optJSONObject(i);
                if (item != null) received.add(item);
            }
            if (!append) {
                cards.clear();
                index = 0;
            }
            if (received.isEmpty() && !append) {
                JSONObject local = hasFilter() ? null : localCard();
                fallback = local != null;
                if (local != null) cards.add(local);
                banner.setVisibility(fallback ? VISIBLE : GONE);
            } else {
                cards.addAll(received);
                fallback = false;
                banner.setVisibility(GONE);
            }
            for (JSONObject item : received) {
                String name = item.optString("technology");
                if (!name.isEmpty()) technologies.add(name);
            }
            total = Math.max(page.optInt("total"), cards.size());
            markedCount = Math.max(0, page.optInt("marked_count", markedCount));
            if (append && !received.isEmpty()) index = Math.min(index + 1, cards.size() - 1);
            render(!append);
        }, message -> {
            if (request != generation) return;
            loading = false;
            loadingMore = false;
            if (append) {
                toast(message);
                return;
            }
            failed = true;
            statusMessage = message;
            if (!cards.isEmpty()) toast(message + "，已保留当前卡片");
            render(false);
        });
    }

    private void step(int delta) {
        if (cards.isEmpty()) return;
        int target = index + delta;
        if (target < 0) {
            toast("已经是第一张");
            return;
        }
        if (target >= cards.size()) {
            if (cards.size() < total && !loadingMore) load(cards.size(), true);
            else toast("已经是最后一张");
            return;
        }
        index = target;
        render(true);
    }

    private void toggleMark() {
        JSONObject item = current();
        if (item == null || marking) return;
        String cardId = item.optString("card_id");
        boolean marked = !item.optBoolean("marked");
        marking = true;
        actions.write("POST", NativeWorkspace.API + "/bagu/" + Uri.encode(cardId) + "/annotation",
                NativeWorkspace.object("marked", marked, "note", item.optString("note")),
                result -> {
                    marking = false;
                    try {
                        item.put("marked", marked);
                    } catch (org.json.JSONException error) {
                        return;
                    }
                    markedCount = Math.max(0, markedCount + (marked ? 1 : -1));
                    toast(marked ? "已收藏，可在复习时优先看" : "已取消收藏");
                    render(false);
                },
                message -> {
                    marking = false;
                    toast(message);
                });
    }

    private void submitReview(String rating) {
        JSONObject item = current();
        if (item == null || reviewing) return;
        reviewing = true;
        setReviewEnabled(false);
        String cardId = item.optString("card_id");
        actions.write("POST", NativeWorkspace.API + "/bagu/" + Uri.encode(cardId) + "/review",
                NativeWorkspace.object("rating", rating), result -> {
                    reviewing = false;
                    setReviewEnabled(true);
                    reviews.put(cardId, result);
                    updateReviewHint();
                    flip(false);
                    toast("已记录 · " + nextReview(result));
                }, message -> {
                    reviewing = false;
                    setReviewEnabled(true);
                    toast(message);
                });
    }

    private String nextReview(JSONObject result) {
        String next = formatReview(result.optString("next_review_at"));
        return next.isEmpty() ? "已加入复习" : "下次复习 " + next;
    }

    private static String formatReview(String value) {
        if (value == null || value.isEmpty()) return "";
        try {
            return OffsetDateTime.parse(value).atZoneSameInstant(CalendarProjection.DISPLAY_ZONE)
                    .format(REVIEW_TIME);
        } catch (java.time.DateTimeException error) {
            return value;
        }
    }

    // ---------------------------------------------------------------- 渲染

    private void render(boolean toFront) {
        JSONObject item = current();
        boolean has = item != null;
        card.setVisibility(has ? VISIBLE : GONE);
        status.setVisibility(has ? GONE : VISIBLE);
        pagerRow.setVisibility(has ? VISIBLE : GONE);
        reviewRow.setVisibility(has ? VISIBLE : GONE);
        reviewHint.setVisibility(has && reviews.containsKey(item.optString("card_id")) ? VISIBLE : GONE);
        updateChips();
        if (!has) {
            renderStatus();
            return;
        }
        if (toFront) showingBack = false;
        card.setRotationY(0f);
        front.setVisibility(showingBack ? GONE : VISIBLE);
        back.setVisibility(showingBack ? VISIBLE : GONE);
        renderFront(item);
        renderBack(item);
        updateReviewHint();
        previous.setEnabled(index > 0);
        next.setEnabled(index + 1 < cards.size() || cards.size() < total);
    }

    private void renderStatus() {
        status.removeAllViews();
        if (loading) {
            ProgressBar spinner = new ProgressBar(getContext(), null, android.R.attr.progressBarStyleSmall);
            spinner.setIndeterminate(true);
            status.addView(spinner, new LayoutParams(dp(28), dp(28)));
            TextView label = text("正在加载八股卡片…", 15, MUTED, false);
            label.setGravity(Gravity.CENTER);
            label.setPadding(0, dp(10), 0, 0);
            status.addView(label);
            return;
        }
        if (failed) {
            TextView label = text(statusMessage.isEmpty() ? "暂时无法加载" : statusMessage, 15, MUTED, false);
            label.setGravity(Gravity.CENTER);
            status.addView(label);
            Button retry = button("重试", NativeButtons.Role.TONAL);
            retry.setOnClickListener(view -> load(0, false));
            LayoutParams slot = new LayoutParams(-2, dp(48));
            slot.topMargin = dp(12);
            status.addView(retry, slot);
            return;
        }
        TextView title = text(hasFilter() ? "没有符合条件的卡片" : "八股广场暂时还没有卡片", 16, INK, true);
        title.setGravity(Gravity.CENTER);
        status.addView(title);
        TextView hint = text(hasFilter() ? "换个技术栈或关键词试试" : "先记录面经，或者稍后再来看看", 13, MUTED, false);
        hint.setGravity(Gravity.CENTER);
        hint.setPadding(0, dp(6), 0, 0);
        status.addView(hint);
        if (hasFilter()) {
            Button clear = button("清空筛选", NativeButtons.Role.OUTLINED);
            clear.setOnClickListener(view -> clearFilters());
            LayoutParams slot = new LayoutParams(-2, dp(48));
            slot.topMargin = dp(12);
            status.addView(clear, slot);
        }
    }

    private void renderFront(JSONObject item) {
        front.removeAllViews();
        LinearLayout header = new LinearLayout(getContext());
        header.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout tags = new LinearLayout(getContext());
        tags.setGravity(Gravity.CENTER_VERTICAL);
        tags.addView(pill(categoryLabel(item.optString("category")), TEAL, TONAL));
        String difficulty = difficultyLabel(item.optString("difficulty"));
        if (!difficulty.isEmpty()) tags.addView(pill(difficulty, MUTED, PALE));
        String technology = pretty(item.optString("technology"));
        if (!technology.isEmpty()) tags.addView(pill(technology, MUTED, PALE));
        header.addView(tags, new LayoutParams(0, -2, 1));
        header.addView(markButton(item));
        front.addView(header);

        TextView line = text(progressText(), 13, MUTED, false);
        line.setPadding(0, dp(10), 0, 0);
        front.addView(line);

        LinearLayout middle = new LinearLayout(getContext());
        middle.setOrientation(VERTICAL);
        middle.setGravity(Gravity.CENTER);
        TextView question = text(item.optString("question"), 22, INK, true);
        question.setGravity(Gravity.CENTER);
        question.setLineSpacing(dp(5), 1f);
        middle.addView(question);
        front.addView(middle, new LayoutParams(-1, 0, 1));

        TextView hint = text("轻点卡片查看答案 ›", 13, TEAL, true);
        hint.setGravity(Gravity.CENTER);
        front.addView(hint);
    }

    private void renderBack(JSONObject item) {
        back.removeAllViews();
        LinearLayout header = new LinearLayout(getContext());
        header.setGravity(Gravity.CENTER_VERTICAL);
        header.addView(text("这张卡的答案", 16, INK, true), new LayoutParams(0, -2, 1));
        header.addView(markButton(item));
        back.addView(header);
        View divider = new View(getContext());
        divider.setBackgroundColor(LINE);
        LayoutParams dividerSlot = new LayoutParams(-1, dp(1));
        dividerSlot.topMargin = dp(6);
        back.addView(divider, dividerSlot);

        ScrollView scroll = new ScrollView(getContext());
        scroll.setFillViewport(true);
        LinearLayout content = new LinearLayout(getContext());
        content.setOrientation(VERTICAL);
        content.setPadding(0, dp(4), dp(6), dp(8));

        JSONArray points = item.optJSONArray("answer_points");
        boolean any = false;
        if (points != null && points.length() > 0) {
            content.addView(section("答案要点", points.length() + " 条"));
            for (int i = 0; i < points.length(); i++) {
                JSONObject point = points.optJSONObject(i);
                if (point == null) continue;
                boolean required = point.optBoolean("required");
                LinearLayout row = new LinearLayout(getContext());
                row.setPadding(0, dp(4), 0, dp(4));
                TextView marker = text(required ? "必答" : "补充", 11, required ? TEAL : MUTED, true);
                marker.setBackground(rounded(required ? TONAL : PALE, 8));
                marker.setPadding(dp(7), dp(2), dp(7), dp(2));
                row.addView(marker);
                TextView body = text(point.optString("text"), 15, INK, false);
                body.setPadding(dp(10), 0, 0, 0);
                row.addView(body, new LayoutParams(0, -2, 1));
                content.addView(row);
                any = true;
            }
        }

        String reference = item.optString("reference_answer");
        if (!reference.isEmpty()) {
            content.addView(section("参考答案", ""));
            TextView body = text(reference, 15, INK, false);
            body.setLineSpacing(dp(4), 1f);
            body.setPadding(dp(14), dp(10), dp(14), dp(12));
            body.setBackground(rounded(0xfff6fafb, 12, LINE));
            content.addView(body);
            any = true;
        }

        JSONArray mistakes = item.optJSONArray("common_mistakes");
        if (mistakes != null && mistakes.length() > 0) {
            content.addView(section("常见错误", ""));
            for (int i = 0; i < mistakes.length(); i++) {
                String mistake = mistakes.optString(i);
                if (mistake.isEmpty()) continue;
                TextView body = text("· " + mistake, 14, MUTED, false);
                body.setLineSpacing(dp(3), 1f);
                body.setPadding(0, dp(3), 0, dp(3));
                content.addView(body);
                any = true;
            }
        }

        JSONArray followUps = item.optJSONArray("follow_up_topics");
        if (followUps != null && followUps.length() > 0) {
            content.addView(section("追问方向", ""));
            LinearLayout wrap = new LinearLayout(getContext());
            wrap.setOrientation(VERTICAL);
            for (int i = 0; i < followUps.length(); i++) {
                String topic = followUps.optString(i);
                if (topic.isEmpty()) continue;
                TextView body = text("› " + topic, 14, TEAL, false);
                body.setPadding(0, dp(3), 0, dp(3));
                wrap.addView(body);
                any = true;
            }
            content.addView(wrap);
        }

        String note = item.optString("note");
        if (!note.isEmpty()) {
            content.addView(section("我的笔记", ""));
            TextView body = text(note, 14, INK, false);
            body.setBackground(rounded(0xfffffbeb, 12, 0xfff0e2bd));
            body.setPadding(dp(14), dp(10), dp(14), dp(12));
            content.addView(body);
            any = true;
        }

        if (!any) content.addView(text("这张卡还没有整理答案，先按自己的理解复述一遍。", 14, MUTED, false));
        scroll.addView(content);
        back.addView(scroll, new LayoutParams(-1, 0, 1));

        Button backToQuestion = button("‹ 回到问题", NativeButtons.Role.TEXT);
        backToQuestion.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
        backToQuestion.setOnClickListener(view -> flip(false));
        back.addView(backToQuestion, new LayoutParams(-1, dp(48)));
    }

    private Button markButton(JSONObject item) {
        boolean marked = item.optBoolean("marked");
        Button mark = button(marked ? "已收藏" : "收藏",
                marked ? NativeButtons.Role.TONAL : NativeButtons.Role.OUTLINED);
        mark.setOnClickListener(view -> toggleMark());
        return mark;
    }

    private void updateReviewHint() {
        JSONObject item = current();
        JSONObject review = item == null ? null : reviews.get(item.optString("card_id"));
        if (review == null) {
            reviewHint.setVisibility(GONE);
            return;
        }
        reviewHint.setVisibility(VISIBLE);
        String next = formatReview(review.optString("next_review_at"));
        String text = "已复习 " + Math.max(1, review.optInt("review_count")) + " 次";
        if (!next.isEmpty()) text += " · 下次复习 " + next;
        if (review.optInt("interval_days") > 0) text += " · 间隔 " + review.optInt("interval_days") + " 天";
        reviewHint.setText(text);
    }

    private String progressText() {
        String value = "第 " + (index + 1) + " / " + Math.max(cards.size(), 1) + " 张";
        if (markedCount > 0) value += " · 已收藏 " + markedCount;
        return value;
    }

    private void setReviewEnabled(boolean enabled) {
        again.setEnabled(enabled);
        good.setEnabled(enabled);
    }

    private void flip(boolean toBack) {
        if (flipping || showingBack == toBack) return;
        flipping = true;
        float half = 90f;
        card.animate().rotationY(showingBack ? -half : half).setDuration(130)
                .setInterpolator(new AccelerateInterpolator())
                .withEndAction(() -> {
                    showingBack = toBack;
                    front.setVisibility(toBack ? GONE : VISIBLE);
                    back.setVisibility(toBack ? VISIBLE : GONE);
                    card.setRotationY(showingBack ? -half : half);
                    card.animate().rotationY(0f).setDuration(150)
                            .setInterpolator(new DecelerateInterpolator())
                            .withEndAction(() -> flipping = false).start();
                }).start();
    }

    // ---------------------------------------------------------------- 筛选

    private LinearLayout buildFilters() {
        LinearLayout bar = new LinearLayout(getContext());
        bar.setOrientation(VERTICAL);
        bar.setBackgroundColor(WHITE);
        bar.setPadding(dp(16), dp(8), dp(16), dp(6));

        LinearLayout row = new LinearLayout(getContext());
        row.setGravity(Gravity.CENTER_VERTICAL);
        search = new EditText(getContext());
        search.setSingleLine(true);
        search.setTextSize(14);
        search.setHint("搜索八股题目，例如 索引");
        search.setHintTextColor(0xff91a0a8);
        search.setContentDescription("搜索八股题目");
        search.setMinHeight(dp(48));
        search.setPadding(dp(14), 0, dp(14), 0);
        search.setBackground(rounded(0xfff2f6f7, 12, LINE));
        search.setFilters(new InputFilter[]{new InputFilter.LengthFilter(60)});
        search.setImeOptions(EditorInfo.IME_ACTION_SEARCH);
        search.setInputType(android.text.InputType.TYPE_CLASS_TEXT);
        search.setOnEditorActionListener((view, actionId, event) -> {
            if (actionId == EditorInfo.IME_ACTION_SEARCH) {
                applyFilters();
                return true;
            }
            return false;
        });
        row.addView(search, new LayoutParams(0, dp(48), 1));
        Button apply = button("搜索", NativeButtons.Role.TONAL);
        apply.setOnClickListener(view -> applyFilters());
        LayoutParams slot = new LayoutParams(-2, dp(48));
        slot.leftMargin = dp(8);
        row.addView(apply, slot);
        bar.addView(row);

        HorizontalScrollView scroll = new HorizontalScrollView(getContext());
        scroll.setHorizontalScrollBarEnabled(false);
        scroll.setClipToPadding(false);
        chips = new LinearLayout(getContext());
        chips.setGravity(Gravity.CENTER_VERTICAL);
        scroll.addView(chips);
        LayoutParams chipsSlot = new LayoutParams(-1, -2);
        chipsSlot.topMargin = dp(6);
        bar.addView(scroll, chipsSlot);
        return bar;
    }

    private void applyFilters() {
        query = search.getText().toString().trim();
        hideKeyboard();
        load(0, false);
    }

    private void clearFilters() {
        query = "";
        technology = "";
        search.setText("");
        hideKeyboard();
        load(0, false);
    }

    private boolean hasFilter() {
        return !query.isEmpty() || !technology.isEmpty();
    }

    private void updateChips() {
        if (chips == null) return;
        chips.removeAllViews();
        addChip("全部", technology.isEmpty(), "");
        for (String name : technologies) addChip(pretty(name), name.equals(technology), name);
    }

    private void addChip(String label, boolean active, String value) {
        Button chip = button(label, active ? NativeButtons.Role.TONAL : NativeButtons.Role.OUTLINED);
        chip.setTextSize(13);
        chip.setPadding(dp(12), 0, dp(12), 0);
        chip.setSelected(active);
        chip.setOnClickListener(view -> {
            if (value.equals(technology)) return;
            technology = value;
            load(0, false);
        });
        LayoutParams slot = new LayoutParams(-2, dp(48));
        slot.rightMargin = dp(8);
        chips.addView(chip, slot);
    }

    // ---------------------------------------------------------------- 本机兜底

    /**
     * 合成夹具没有八股数据时，用打包进 debug 验收包的样例卡撑起界面。
     * 只在 debug 构建里读得到这份资源，正式包会直接走空状态。
     */
    private JSONObject localCard() {
        if (!BuildConfig.DEBUG) return null;
        try (InputStream stream = getContext().getAssets().open("bagu_cards_v1.json")) {
            ByteArrayOutputStream buffer = new ByteArrayOutputStream();
            byte[] chunk = new byte[8192];
            int count;
            while ((count = stream.read(chunk)) >= 0) buffer.write(chunk, 0, count);
            JSONArray list = new JSONObject(new String(buffer.toByteArray(), StandardCharsets.UTF_8))
                    .optJSONArray("cards");
            JSONObject first = list == null ? null : list.optJSONObject(0);
            if (first == null) return null;
            JSONObject card = new JSONObject(first.toString());
            card.put("marked", false);
            card.put("note", "");
            return card;
        } catch (Exception error) {
            return null;
        }
    }

    // ---------------------------------------------------------------- 小工具

    private JSONObject current() {
        return index >= 0 && index < cards.size() ? cards.get(index) : null;
    }

    private static String categoryLabel(String value) {
        return switch (value) {
            case "project" -> "项目";
            case "algorithm" -> "算法";
            case "other" -> "其他";
            case "reverse" -> "反问";
            default -> "八股";
        };
    }

    private static String difficultyLabel(String value) {
        return switch (value) {
            case "easy" -> "简单";
            case "medium" -> "中等";
            case "hard" -> "困难";
            default -> value == null ? "" : value;
        };
    }

    private static String pretty(String value) {
        if (value == null) return "";
        String name = value.trim();
        if (name.isEmpty()) return "";
        return switch (name.toLowerCase(Locale.ROOT)) {
            case "mysql" -> "MySQL";
            case "redis" -> "Redis";
            case "java" -> "Java";
            case "jvm" -> "JVM";
            case "spring" -> "Spring";
            case "kafka" -> "Kafka";
            case "linux" -> "Linux";
            case "network" -> "网络";
            case "os" -> "操作系统";
            case "python" -> "Python";
            case "go" -> "Go";
            case "docker" -> "Docker";
            case "http" -> "HTTP";
            case "tcp" -> "TCP";
            case "postgresql" -> "PostgreSQL";
            default -> name;
        };
    }

    private LinearLayout section(String title, String extra) {
        LinearLayout row = new LinearLayout(getContext());
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(0, dp(16), 0, dp(6));
        row.addView(text(title, 15, INK, true), new LayoutParams(0, -2, 1));
        if (!extra.isEmpty()) row.addView(text(extra, 12, MUTED, false));
        return row;
    }

    private TextView pill(String label, int color, int fill) {
        TextView view = text(label, 12, color, true);
        view.setMaxLines(1);
        view.setEllipsize(TextUtils.TruncateAt.END);
        view.setMaxWidth(dp(96));
        view.setBackground(rounded(fill, 8));
        view.setPadding(dp(8), dp(3), dp(8), dp(3));
        LayoutParams slot = new LayoutParams(-2, -2);
        slot.rightMargin = dp(6);
        view.setLayoutParams(slot);
        return view;
    }

    private GradientDrawable surface() {
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(WHITE);
        shape.setCornerRadius(dp(16));
        shape.setStroke(dp(1), LINE);
        return shape;
    }

    private GradientDrawable rounded(int fill, int radius) {
        return rounded(fill, radius, 0);
    }

    private GradientDrawable rounded(int fill, int radius, int stroke) {
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(fill);
        shape.setCornerRadius(dp(radius));
        if (stroke != 0) shape.setStroke(dp(1), stroke);
        return shape;
    }

    private Button button(String label, NativeButtons.Role role) {
        return NativeButtons.make(getContext(), label, role);
    }

    private TextView text(String content, int size, int color, boolean bold) {
        TextView view = new TextView(getContext());
        view.setText(content);
        view.setTextSize(size);
        view.setTextColor(color);
        if (bold) view.setTypeface(null, Typeface.BOLD);
        return view;
    }

    private void toast(String message) {
        android.widget.Toast.makeText(getContext(), message, android.widget.Toast.LENGTH_SHORT).show();
    }

    private void hideKeyboard() {
        InputMethodManager manager = getContext().getSystemService(InputMethodManager.class);
        if (manager != null) manager.hideSoftInputFromWindow(getWindowToken(), 0);
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }
}
