package xyz.hunaochufang.awesomeinterview;

import android.content.Context;
import android.content.SharedPreferences;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONObject;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashMap;
import java.util.IdentityHashMap;
import java.util.List;

/** Native reading surface for public and owner-scoped interview experiences. */
final class NativeExperienceReader extends LinearLayout {
    private static final int INK = 0xff192b3d, MUTED = 0xff576b79, TEAL = 0xff007a7f;
    private static final int LINE = 0xffdce8e8, WHITE = 0xffffffff;
    private final SharedPreferences preferences;
    private final LinearLayout body, toolbar;
    private final ScrollView scroll;
    private final Runnable retry;
    private JSONObject detail;
    private boolean tree;

    NativeExperienceReader(Context context, Runnable back, Runnable retry, Runnable edit) {
        super(context);
        this.retry = retry;
        preferences = context.getSharedPreferences("experience-reading", Context.MODE_PRIVATE);
        tree = preferences.getBoolean("tree", true);
        setOrientation(VERTICAL);
        setBackgroundColor(0xfff6f9fa);
        LinearLayout header = new LinearLayout(context);
        header.setGravity(Gravity.CENTER_VERTICAL);
        header.setPadding(dp(8), 0, dp(12), 0);
        header.setBackgroundColor(WHITE);
        Button backButton = button("‹ 返回", NativeButtons.Role.TEXT, back);
        header.addView(backButton);
        header.addView(text("面经详情", 16, INK, true), new LayoutParams(0, -2, 1));
        if (edit != null) header.addView(button("编辑", NativeButtons.Role.TEXT, edit));
        addView(header, new LayoutParams(-1, -2));
        toolbar = new LinearLayout(context);
        toolbar.setPadding(dp(16), dp(4), dp(16), dp(8));
        toolbar.setBackgroundColor(WHITE);
        toolbar.setVisibility(GONE);
        addView(toolbar, new LayoutParams(-1, -2));
        scroll = new ScrollView(context);
        scroll.setFillViewport(true);
        body = new LinearLayout(context);
        body.setOrientation(VERTICAL);
        body.setPadding(dp(16), dp(16), dp(16), dp(24));
        scroll.addView(body);
        addView(scroll, new LayoutParams(-1, 0, 1));
        showLoading();
    }

    void showLoading() { showStatus("正在加载面经…", false); }
    void showError(String message) { showStatus(message, true); }

    private void showStatus(String message, boolean canRetry) {
        body.removeAllViews();
        toolbar.setVisibility(GONE);
        body.addView(text(message, 15, MUTED, false));
        if (canRetry) body.addView(button("重试", NativeButtons.Role.TONAL, retry));
    }

    void showDetail(JSONObject value) {
        detail = value;
        render();
    }

    private void render() {
        toolbar.setVisibility(VISIBLE);
        toolbar.removeAllViews();
        addPreset("列表", false);
        addPreset("线条层级", true);
        body.removeAllViews();
        JSONObject item = detail.optJSONObject("experience");
        if (item == null) {
            showError("面经内容暂不可用");
            return;
        }
        body.addView(text(item.optString("title"), 25, INK, true));
        ArrayList<String> metadata = new ArrayList<>();
        for (String key : new String[]{"company", "position", "interview_round"}) addValue(metadata, item, key);
        addValue(metadata, detail, "author");
        String date = NativeWorkspace.value(item, "interviewed_at");
        if (date.length() >= 10) metadata.add(date.substring(0, 10));
        if (item.optInt("total_minutes") > 0) metadata.add(item.optInt("total_minutes") + " 分钟");
        if (!metadata.isEmpty()) body.addView(text(String.join("  ·  ", metadata), 13, MUTED, false));

        List<JSONObject> questions = new ArrayList<>(NativeWorkspace.rows(detail, "questions"));
        if (questions.isEmpty()) questions.addAll(NativeWorkspace.rows(item, "questions"));
        questions.sort(Comparator.comparingInt(q -> q.optInt("asked_order", Integer.MAX_VALUE)));
        if (!questions.isEmpty()) {
            body.addView(section("面试问题", questions.size() + " 道"));
            List<Question> hierarchy = hierarchy(questions);
            if (!tree) hierarchy.sort(Comparator.comparingInt(q -> q.data().optInt("asked_order", Integer.MAX_VALUE)));
            for (Question question : hierarchy) addQuestion(question);
        }
        String note = NativeWorkspace.value(item, "note_text");
        if (!note.isEmpty() && questions.isEmpty()) addTextSection("面经正文", note);
        if (!note.isEmpty() && !questions.isEmpty()) {
            TextView original = text(note, 15, INK, false);
            original.setVisibility(GONE);
            Button show = NativeButtons.make(getContext(), "展开原始记录 ›", NativeButtons.Role.TEXT);
            show.setOnClickListener(v -> {
                boolean expand = original.getVisibility() == GONE;
                original.setVisibility(expand ? VISIBLE : GONE);
                show.setText(expand ? "收起原始记录" : "展开原始记录 ›");
            });
            addCard(show, 0);
            body.addView(original);
        }
        String feeling = NativeWorkspace.value(item, "feeling");
        if (!feeling.isEmpty()) addTextSection("面试感受", feeling);
        if (questions.isEmpty() && note.isEmpty() && feeling.isEmpty())
            body.addView(section("这篇面经暂无正文", ""));
        scroll.scrollTo(0, 0);
    }

    private void addPreset(String label, boolean next) {
        Button preset = button(label, tree == next ? NativeButtons.Role.PRIMARY : NativeButtons.Role.TONAL, () -> {
            if (tree == next) return;
            tree = next;
            preferences.edit().putBoolean("tree", tree).apply();
            render();
        });
        preset.setSelected(tree == next);
        LayoutParams slot = new LayoutParams(0, dp(48), 1);
        if (next) slot.leftMargin = dp(8);
        toolbar.addView(preset, slot);
    }

    private static void addValue(List<String> values, JSONObject data, String key) {
        String value = NativeWorkspace.value(data, key);
        if (!value.isEmpty()) values.add(value);
    }

    private record Question(JSONObject data, String number, int depth) { }

    private static List<Question> hierarchy(List<JSONObject> input) {
        var indexed = new HashMap<String, JSONObject>();
        for (JSONObject question : input) {
            String id = NativeWorkspace.value(question, "id");
            if (!id.isEmpty()) indexed.putIfAbsent(id, question);
        }
        var children = new IdentityHashMap<JSONObject, List<JSONObject>>();
        List<JSONObject> roots = new ArrayList<>();
        for (JSONObject question : input) {
            JSONObject parent = indexed.get(NativeWorkspace.value(question, "parent_question_id"));
            if (parent == null || parent == question) roots.add(question);
            else children.computeIfAbsent(parent, unused -> new ArrayList<>()).add(question);
        }
        Comparator<JSONObject> sibling = Comparator.comparingInt(
                question -> question.optInt("sibling_order", question.optInt("asked_order", Integer.MAX_VALUE)));
        roots.sort(sibling);
        for (List<JSONObject> group : children.values()) group.sort(sibling);
        var seen = Collections.newSetFromMap(new IdentityHashMap<JSONObject, Boolean>());
        List<Question> output = new ArrayList<>();
        List<JSONObject> candidates = new ArrayList<>(roots);
        candidates.addAll(input);
        int root = 0;
        for (JSONObject item : candidates) {
            if (seen.contains(item)) continue;
            var pending = new ArrayDeque<Question>();
            pending.push(new Question(item, "Q" + ++root, 0));
            while (!pending.isEmpty()) {
                Question current = pending.pop();
                if (!seen.add(current.data())) continue;
                output.add(current);
                List<JSONObject> nested = children.getOrDefault(current.data(), Collections.emptyList());
                for (int i = nested.size() - 1; i >= 0; i--)
                    pending.push(new Question(nested.get(i), current.number() + "." + (i + 1), current.depth() + 1));
            }
        }
        return output;
    }

    private void addQuestion(Question item) {
        JSONObject q = item.data();
        LinearLayout row = new LinearLayout(getContext());
        row.setPadding(dp(12), dp(10), dp(12), dp(12));
        row.setBackground(shape());
        if (tree) {
            View rail = new View(getContext());
            rail.setBackgroundColor(item.depth() == 0 ? 0xff74b6b5 : LINE);
            LayoutParams lane = new LayoutParams(dp(2), -1);
            lane.rightMargin = dp(11);
            row.addView(rail, lane);
        }
        LinearLayout words = new LinearLayout(getContext());
        words.setOrientation(VERTICAL);
        String category = switch (q.optString("category")) {
            case "project" -> "项目问题";
            case "fundamentals" -> "八股问题";
            case "algorithm" -> "算法题";
            case "reverse" -> "反问";
            default -> "其他";
        };
        words.addView(text(item.number() + "  ·  " + category, 12, TEAL, true));
        words.addView(text(q.optString("question_text"), 16, INK, true));
        addAnswer(words, q, "on_site_answer", "现场回答");
        addAnswer(words, q, "review_answer", "复盘答案");
        addAnswer(words, q, "interviewer_answer", "面试官回答");
        row.addView(words, new LayoutParams(0, -2, 1));
        addCard(row, tree ? 14 * Math.min(item.depth(), 4) : 0);
    }

    private void addAnswer(LinearLayout parent, JSONObject item, String key, String label) {
        String value = NativeWorkspace.value(item, key);
        if (value.isEmpty()) return;
        TextView caption = text(label, 12, TEAL, true);
        caption.setPadding(0, dp(8), 0, 0);
        parent.addView(caption);
        parent.addView(text(value, 14, INK, false));
    }

    private void addTextSection(String heading, String value) {
        body.addView(section(heading, ""));
        TextView content = text(value, 15, INK, false);
        content.setPadding(dp(14), dp(10), dp(14), dp(12));
        content.setBackground(shape());
        addCard(content, 0);
    }

    private View section(String title, String count) {
        LinearLayout row = new LinearLayout(getContext());
        row.setPadding(0, dp(18), 0, dp(8));
        row.addView(text(title, 17, INK, true), new LayoutParams(0, -2, 1));
        if (!count.isEmpty()) row.addView(text(count, 12, MUTED, false));
        return row;
    }

    private void addCard(View card, int indent) {
        LayoutParams slot = new LayoutParams(-1, -2);
        slot.leftMargin = dp(indent);
        slot.topMargin = dp(6);
        body.addView(card, slot);
    }

    private GradientDrawable shape() {
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(WHITE);
        shape.setCornerRadius(dp(16));
        shape.setStroke(dp(1), LINE);
        return shape;
    }

    private Button button(String label, NativeButtons.Role role, Runnable action) {
        Button view = NativeButtons.make(getContext(), label, role);
        view.setOnClickListener(v -> action.run());
        return view;
    }

    private TextView text(String content, int size, int color, boolean bold) {
        TextView view = new TextView(getContext());
        view.setText(content);
        view.setTextColor(color);
        view.setTextSize(size);
        if (bold) view.setTypeface(null, Typeface.BOLD);
        return view;
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }
}
