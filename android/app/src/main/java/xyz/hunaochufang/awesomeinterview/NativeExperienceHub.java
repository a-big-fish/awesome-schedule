package xyz.hunaochufang.awesomeinterview;

import android.app.Activity;
import android.app.AlertDialog;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.text.Editable;
import android.text.InputFilter;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.inputmethod.InputMethodManager;
import android.widget.AbsListView;
import android.widget.ArrayAdapter;
import android.widget.BaseAdapter;
import android.widget.Button;
import android.widget.EditText;
import android.widget.HorizontalScrollView;
import android.widget.LinearLayout;
import android.widget.ListView;
import android.widget.ScrollView;
import android.widget.Spinner;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.time.Instant;
import java.time.OffsetDateTime;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.UUID;
import java.util.concurrent.Executor;
import java.util.function.Consumer;
import java.util.regex.Pattern;

/** Public feed, device-only quick note editor and the 八股广场 memory cards. */
final class NativeExperienceHub extends LinearLayout {
    interface Actions {
        void list(String path, Consumer<JSONObject> success, Consumer<String> failure);
        void publish(JSONObject note, Consumer<String> completion);
        void own();
        void baguList(String path, NativeBaguStore.PageRequest request,
                      Consumer<NativeBaguStore.PageResult> success, Consumer<String> failure);
        void baguWrite(String method, String path, JSONObject body, Consumer<JSONObject> success,
                       Consumer<String> failure);
        void baguFavorite(String owner, JSONObject card, boolean marked, Consumer<Boolean> complete);
        void screenChanged();
    }

    private enum Screen { PLAZA, BAGU, EDITOR, DRAFTS, DETAIL }
    private static final int INK = Color.rgb(23, 41, 61);
    private static final int MUTED = Color.rgb(71, 93, 108);
    private static final int PAPER = Color.rgb(248, 251, 252);
    private static final int LINE = Color.rgb(224, 234, 237);
    private static final int ROW_DP = 116;
    private static final DateTimeFormatter DATE = DateTimeFormatter.ofPattern("yyyy-MM-dd");
    private static final Pattern FIELD = Pattern.compile("^\\s*(?:[-*]\\s*)?(标题|公司|岗位|职位)[ 　]*[:：][ 　]*(.+)$");
    private static final Pattern COMPANY_IN_TITLE = Pattern.compile(
            "^(字节跳动|字节|腾讯|阿里巴巴|阿里|美团|百度|京东|小米|快手|华为|拼多多|滴滴|网易|携程|微软|蚂蚁)(?=.{0,30}(?:[初一二三四五]面|面试))");

    private final Activity activity;
    private final Actions actions;
    private final Executor writer;
    private final LinearLayout navigation, body;
    private final HorizontalScrollView navScroll;
    private final NativeBaguPlaza bagu;
    private final LinearLayout plazaView;
    private final ListView feed;
    private final TextView footer;
    private final FeedAdapter adapter;
    private final ArrayList<JSONObject> posts = new ArrayList<>();
    private final LinkedHashMap<String, JSONObject> drafts = new LinkedHashMap<>();
    private String owner = "", titleFilter = "", companyFilter = "", technologyFilter = "", order = "newest";
    private int nextPage = 1, pageSize, generation, ownerGeneration;
    private boolean loading, canRetry, userScrolled, firstPageLoaded, draftsLoaded, publishing, filterOpen;
    private Screen screen = Screen.PLAZA;
    private EditText note;
    private TextView saveState;
    private String draftId;
    private boolean dirty;
    private final Runnable savePending = this::flushDraft;
    private Runnable resetFilters;
    private int detailGeneration;
    private int feedPosition, feedOffset;
    private Runnable detailBack;

    /** writer 是 MainActivity 的 localWrites，销毁后已关闭，排队任务再次提交会抛异常。 */
    private void submit(Runnable task) {
        try {writer.execute(task);}
        catch (java.util.concurrent.RejectedExecutionException ignored) { }
    }

    NativeExperienceHub(Activity activity, Actions actions, Executor writer) {
        super(activity);
        this.activity = activity;
        this.actions = actions;
        this.writer = writer;
        setOrientation(VERTICAL);
        setBackgroundColor(PAPER);
        navigation = new LinearLayout(activity);
        navigation.setGravity(Gravity.CENTER_HORIZONTAL);
        navigation.setPadding(dp(10), dp(4), dp(10), dp(4));
        navScroll = new HorizontalScrollView(activity);
        navScroll.setHorizontalScrollBarEnabled(false);
        navScroll.setFillViewport(true);
        navScroll.setBackgroundColor(Color.WHITE);
        navScroll.addView(navigation);
        addView(navScroll, new LayoutParams(-1, -2));
        body = new LinearLayout(activity);
        body.setOrientation(VERTICAL);
        addView(body, new LayoutParams(-1, 0, 1));

        bagu = new NativeBaguPlaza(activity, new NativeBaguPlaza.Actions() {
            @Override public void list(String path, NativeBaguStore.PageRequest request,
                                       Consumer<NativeBaguStore.PageResult> success, Consumer<String> failure) {
                actions.baguList(path, request, success, failure);
            }
            @Override public void write(String method, String path, JSONObject body,
                                        Consumer<JSONObject> success, Consumer<String> failure) {
                actions.baguWrite(method, path, body, success, failure);
            }
            @Override public void favorite(String owner, JSONObject card, boolean marked, Consumer<Boolean> complete) {
                actions.baguFavorite(owner, card, marked, complete);
            }
        });

        plazaView = new LinearLayout(activity);
        plazaView.setOrientation(VERTICAL);
        buildFilters();
        feed = new ListView(activity);
        feed.setContentDescription("面经广场列表");
        feed.setDivider(null);
        feed.setClipToPadding(false);
        feed.setPadding(dp(12), dp(4), dp(12), dp(8));
        footer = text("", 13, false);
        footer.setGravity(Gravity.CENTER);
        footer.setMinHeight(dp(48));
        footer.setOnClickListener(v -> { if (canRetry) loadNext(); });
        feed.addFooterView(footer, null, false);
        adapter = new FeedAdapter();
        feed.setAdapter(adapter);
        feed.setOnItemClickListener((parent, row, index, id) -> {
            if (index < posts.size()) {
                feedPosition = feed.getFirstVisiblePosition();
                feedOffset = feed.getChildCount() > 0 ? feed.getChildAt(0).getTop() - feed.getPaddingTop() : 0;
                openDetail(NativeWorkspace.API + "/plaza/" + Uri.encode(posts.get(index).optString("id")), null,
                        () -> {
                            openPlaza(false);
                            feed.setSelectionFromTop(feedPosition, feedOffset);
                        });
            }
        });
        feed.setOnScrollListener(new AbsListView.OnScrollListener() {
            @Override public void onScrollStateChanged(AbsListView view, int state) {
                if (state == SCROLL_STATE_TOUCH_SCROLL) userScrolled = true;
            }
            @Override public void onScroll(AbsListView view, int first, int visible, int total) {
                if (userScrolled && !canRetry && visible > 0 && first + visible >= total - 1)
                    loadNext();
            }
        });
        plazaView.addView(feed, new LayoutParams(-1, 0, 1));
        feed.addOnLayoutChangeListener((view, l, t, r, b, ol, ot, or, ob) -> startFeed());
        openPlaza(false);
    }

    void setOwner(String account) {
        if (owner.equals(account)) return;
        flushDraft();
        owner = account;
        ownerGeneration++;
        generation++;
        drafts.clear();
        draftsLoaded = false;
        publishing = false;
        posts.clear();
        adapter.notifyDataSetChanged();
        firstPageLoaded = false;
        nextPage = 1;
        pageSize = 0;
        canRetry = false;
        loading = false;
        userScrolled = false;
        draftId = null;
        dirty = false;
        bagu.setOwner(account);
        openPlaza(false);
        if (owner.isEmpty()) return;
        String requested = owner;
        int request = ownerGeneration;
        submit(() -> {
            try {
                JSONArray saved = OfflineStore.loadExperienceDrafts(activity, requested);
                activity.runOnUiThread(() -> {
                    if (request != ownerGeneration) return;
                    for (int i = 0; i < saved.length(); i++) {
                        JSONObject draft = saved.optJSONObject(i);
                        if (draft != null) drafts.putIfAbsent(draft.optString("id"), draft);
                    }
                    draftsLoaded = true;
                    if (screen == Screen.DRAFTS) openDrafts();
                });
            } catch (Exception error) {
                activity.runOnUiThread(() -> {
                    if (request == ownerGeneration) toast("无法读取本机草稿，请重试");
                });
            }
        });
    }

    void openPlaza() { openPlaza(false); }
    void newNote() { openEditor(null); }
    boolean isEditing() { return screen == Screen.EDITOR && getVisibility() == VISIBLE; }

    /** 八股广场自己占满底部操作区，浮动语音入口要让位。 */
    boolean showsBagu() { return screen == Screen.BAGU && getVisibility() == VISIBLE; }

    void leave() {
        if (screen == Screen.BAGU) bagu.close();
        flushDraft();
        hideKeyboard();
    }

    boolean goBack() {
        if (screen == Screen.PLAZA) return false;
        if (screen == Screen.BAGU) {
            if (!bagu.goBack()) openPlaza(false);
            return true;
        }
        if (screen == Screen.DETAIL) detailBack.run();
        else if (screen == Screen.EDITOR) openDrafts();
        else openPlaza(false);
        return true;
    }

    private void show(Screen page, View view) {
        leave();
        screen = page;
        navScroll.setVisibility(page == Screen.DETAIL ? GONE : VISIBLE);
        if (page != Screen.DETAIL) {
            detailGeneration++;
            detailBack = null;
        }
        navigation.removeAllViews();
        String[] names = {"逛面经广场", "逛八股广场", "新建面经", "草稿箱"};
        Screen[] screens = {Screen.PLAZA, Screen.BAGU, Screen.EDITOR, Screen.DRAFTS};
        for (int i = 0; i < screens.length; i++) {
            Screen target = screens[i];
            boolean active = page == target;
            Button entry = button(names[i], active ? NativeButtons.Role.TONAL : NativeButtons.Role.TEXT);
            entry.setSelected(active);
            entry.setPadding(dp(8), 0, dp(8), 0);
            entry.setOnClickListener(v -> {
                if (target == Screen.PLAZA) openPlaza(false);
                else if (target == Screen.BAGU) openBagu();
                else if (target == Screen.DRAFTS) openDrafts();
                else if (screen != Screen.EDITOR) openEditor(null);
            });
            LayoutParams slot = new LayoutParams(-2, dp(48));
            slot.leftMargin = i == 0 ? 0 : dp(2);
            navigation.addView(entry, slot);
            if (active) navScroll.post(() -> reveal(entry));
        }
        if (body.getChildCount() == 1 && body.getChildAt(0) == view) return;
        body.removeAllViews();
        body.addView(view, new LayoutParams(-1, -1));
        actions.screenChanged();
    }

    /** 只在这一项被挤出可视区时才横向滚动，避免小屏上把前一个标签切掉。 */
    private void reveal(View entry) {
        int viewport = navScroll.getWidth();
        if (viewport <= 0) return;
        int scroll = navScroll.getScrollX();
        int target = scroll;
        if (entry.getRight() > scroll + viewport - dp(8)) target = entry.getRight() - viewport + dp(8);
        else if (entry.getLeft() < scroll + dp(8)) target = entry.getLeft() - dp(8);
        if (target != scroll) navScroll.smoothScrollTo(Math.max(0, target), 0);
    }

    void openDetail(String path, Runnable edit, Runnable back) {
        NativeExperienceReader reader = new NativeExperienceReader(activity, back,
                () -> openDetail(path, edit, back), edit);
        detailBack = back;
        show(Screen.DETAIL, reader);
        int requested = ++detailGeneration;
        actions.list(path, result -> {
            if (requested == detailGeneration && isShown()) reader.showDetail(result);
        }, error -> {
            if (requested == detailGeneration && isShown()) reader.showError(error);
        });
    }

    private void openPlaza(boolean refresh) {
        show(Screen.PLAZA, plazaView);
        if (refresh) {
            generation++;
            loading = false;
            canRetry = false;
            userScrolled = false;
            firstPageLoaded = false;
            nextPage = 1;
            posts.clear();
            adapter.notifyDataSetChanged();
            feed.setSelection(0);
        }
        feed.post(this::startFeed);
    }

    private void openBagu() {
        show(Screen.BAGU, bagu);
        bagu.open();
    }

    void refreshBaguFavorites(String account) {
        bagu.refreshFavorites(account, true);
    }

    private void buildFilters() {
        LinearLayout filter = new LinearLayout(activity);
        filter.setOrientation(VERTICAL);
        filter.setPadding(dp(16), 0, dp(16), dp(4));
        filter.setBackgroundColor(Color.WHITE);
        Button toggle = button("筛选与排序  ⌄", NativeButtons.Role.TEXT);
        toggle.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
        filter.addView(toggle, new LayoutParams(-1, dp(44)));
        LinearLayout fields = new LinearLayout(activity);
        fields.setOrientation(VERTICAL);
        EditText title = field("标题关键词", 200);
        EditText company = field("公司关键词", 200);
        EditText technology = field("技术关键词，如 Redis", 100);
        fields.addView(title);
        fields.addView(company);
        fields.addView(technology);
        Spinner sort = new Spinner(activity);
        sort.setContentDescription("时间排序");
        ArrayAdapter<String> options = new ArrayAdapter<>(activity, android.R.layout.simple_spinner_item,
                new String[]{"时间从新到旧", "时间从旧到新"});
        options.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        sort.setAdapter(options);
        LinearLayout row = new LinearLayout(activity);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.addView(sort, new LayoutParams(0, dp(48), 1));
        Button reset = button("重置", NativeButtons.Role.TEXT);
        Button apply = button("应用", NativeButtons.Role.PRIMARY);
        row.addView(reset, new LayoutParams(-2, dp(48)));
        row.addView(apply, new LayoutParams(-2, dp(48)));
        fields.addView(row);
        fields.setVisibility(GONE);
        filter.addView(fields);
        plazaView.addView(filter);
        toggle.setOnClickListener(v -> {
            filterOpen = !filterOpen;
            fields.setVisibility(filterOpen ? VISIBLE : GONE);
            toggle.setText(filterLabel());
            if (!filterOpen) hideKeyboard();
        });
        Runnable accept = () -> {
            titleFilter = input(title);
            companyFilter = input(company);
            technologyFilter = input(technology);
            order = sort.getSelectedItemPosition() == 0 ? "newest" : "oldest";
            filterOpen = false;
            fields.setVisibility(GONE);
            toggle.setText(filterLabel());
            openPlaza(true);
        };
        apply.setOnClickListener(v -> accept.run());
        resetFilters = () -> {
            title.setText("");
            company.setText("");
            technology.setText("");
            sort.setSelection(0);
            accept.run();
        };
        reset.setOnClickListener(v -> resetFilters.run());
    }

    private String filterLabel() {
        int count = (titleFilter.isEmpty() ? 0 : 1) + (companyFilter.isEmpty() ? 0 : 1)
                + (technologyFilter.isEmpty() ? 0 : 1) + ("oldest".equals(order) ? 1 : 0);
        return "筛选与排序" + (count == 0 ? "" : " · " + count) + (filterOpen ? "  ⌃" : "  ⌄");
    }

    private void startFeed() {
        if (!isShown() || screen != Screen.PLAZA || firstPageLoaded || loading || canRetry || feed.getHeight() <= 0) return;
        if (pageSize == 0) {
            int available = feed.getHeight() - feed.getPaddingTop() - feed.getPaddingBottom();
            pageSize = Math.max(2, Math.min(40, ((available + dp(ROW_DP) - 1) / dp(ROW_DP)) * 2));
        }
        loadNext();
    }

    private void loadNext() {
        if (!isShown() || screen != Screen.PLAZA || loading || nextPage <= 0 || pageSize == 0) return;
        loading = true;
        canRetry = false;
        userScrolled = false;
        footer.setText("正在加载…");
        int request = generation;
        String path = new Uri.Builder().path(NativeWorkspace.API + "/plaza")
                .appendQueryParameter("title", titleFilter).appendQueryParameter("company", companyFilter)
                .appendQueryParameter("technology", technologyFilter).appendQueryParameter("order", order)
                .appendQueryParameter("page", Integer.toString(nextPage))
                .appendQueryParameter("page_size", Integer.toString(pageSize)).build().toString();
        actions.list(path, result -> {
            if (request != generation) return;
            JSONArray items = result.optJSONArray("items");
            var known = new java.util.HashSet<String>();
            for (JSONObject post : posts) known.add(post.optString("id"));
            if (items != null) for (int i = 0; i < items.length(); i++) {
                JSONObject post = items.optJSONObject(i);
                if (post != null && known.add(post.optString("id"))) posts.add(post);
            }
            loading = false;
            firstPageLoaded = true;
            nextPage = result.optInt("next_page", 0);
            footer.setText(posts.isEmpty() ? "没有符合条件的面经" :
                    nextPage > 0 ? "继续下滑查看更多" : "已显示全部面经");
            adapter.notifyDataSetChanged();
        }, message -> {
            if (request != generation) return;
            loading = false;
            canRetry = true;
            footer.setText(message + " · 点击重试");
        });
    }

    private void openDrafts() {
        flushDraft();
        LinearLayout content = column();
        TextView label = text("草稿箱", 22, true);
        content.addView(label);
        content.addView(text("草稿仅保存在本机", 13, false));
        Button own = button("我的面经", NativeButtons.Role.TONAL);
        own.setOnClickListener(v -> actions.own());
        content.addView(own, new LayoutParams(-1, dp(48)));
        ArrayList<JSONObject> rows = new ArrayList<>(drafts.values());
        rows.sort(Comparator.comparingLong((JSONObject row) -> row.optLong("updated_at")).reversed());
        if (rows.isEmpty()) {
            content.addView(text(owner.isEmpty() ? "登录后可查看该账号的本机草稿" :
                    draftsLoaded ? "还没有草稿，写下第一条面试记录吧。" : "正在读取本机草稿…", 15, false));
        }
        for (JSONObject draft : rows) {
            String raw = draft.optString("text");
            String headline = fieldsOf(raw)[0];
            String id = draft.optString("id");
            LinearLayout card = column();
            card.setBackground(surface());
            card.setMinimumHeight(dp(80));
            TextView title = text(headline.isEmpty() ? "未命名草稿" : headline, 16, true);
            title.setMaxLines(1);
            title.setEllipsize(android.text.TextUtils.TruncateAt.END);
            card.addView(title);
            card.addView(text(Instant.ofEpochMilli(draft.optLong("updated_at"))
                    .atZone(CalendarProjection.DISPLAY_ZONE).format(DateTimeFormatter.ofPattern("M月d日 HH:mm")), 13, false));
            card.setFocusable(true);
            card.setOnClickListener(v -> openEditor(draft));
            card.setOnLongClickListener(v -> {
                new AlertDialog.Builder(activity).setTitle("删除这份本机草稿？")
                        .setNegativeButton("取消", null)
                        .setPositiveButton("删除", (dialog, button) -> removeDraft(owner, id)).show();
                return true;
            });
            LayoutParams slot = new LayoutParams(-1, -2);
            slot.topMargin = dp(8);
            content.addView(card, slot);
        }
        ScrollView scroll = new ScrollView(activity);
        scroll.setFillViewport(true);
        scroll.addView(content);
        show(Screen.DRAFTS, scroll);
    }

    private void openEditor(JSONObject draft) {
        if (owner.isEmpty()) {
            toast("请登录后再记录面经");
            return;
        }
        LinearLayout editor = column();
        editor.setFocusableInTouchMode(true);
        editor.addView(text("随手记面经", 22, true));
        TextView state = text(draft == null ? "退出时自动存为本机草稿" : "已保存到本机", 13, false);
        editor.addView(state);
        EditText field = new EditText(activity);
        field.setTextSize(16);
        field.setGravity(Gravity.TOP | Gravity.START);
        field.setPadding(dp(16), dp(16), dp(16), dp(16));
        field.setInputType(android.text.InputType.TYPE_CLASS_TEXT |
                android.text.InputType.TYPE_TEXT_FLAG_MULTI_LINE | android.text.InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
        field.setFilters(new InputFilter[]{new InputFilter.LengthFilter(100000)});
        field.setBackground(surface());
        field.setHint("写下记得的问题和回答…\n\n可直接写公司或岗位，例如「公司：字节」");
        if (draft != null) field.setText(draft.optString("text"));
        LayoutParams area = new LayoutParams(-1, 0, 1);
        area.topMargin = dp(8);
        area.bottomMargin = dp(12);
        editor.addView(field, area);
        Button submit = button("预览并发布", NativeButtons.Role.PRIMARY);
        submit.setOnClickListener(v -> previewPublication());
        editor.addView(submit, new LayoutParams(-1, dp(48)));
        show(Screen.EDITOR, editor);
        editor.requestFocus();
        note = field;
        saveState = state;
        draftId = draft == null ? UUID.randomUUID().toString() : draft.optString("id");
        dirty = false;
        field.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) {
                dirty = true;
                state.setText("正在保存到本机…");
                removeCallbacks(savePending);
                postDelayed(savePending, 350);
            }
            @Override public void afterTextChanged(Editable s) {}
        });
    }

    void flushDraft() {
        removeCallbacks(savePending);
        if (screen != Screen.EDITOR || !dirty || note == null || draftId == null || owner.isEmpty()) return;
        String id = draftId, account = owner, raw = note.getText().toString();
        if (raw.trim().isEmpty() && !drafts.containsKey(id)) {
            dirty = false;
            saveState.setText("退出时自动存为本机草稿");
            return;
        }
        JSONObject entry = NativeWorkspace.object("id", id, "text", raw, "updated_at", System.currentTimeMillis());
        drafts.put(id, entry);
        dirty = false;
        submit(() -> {
            try {
                OfflineStore.saveExperienceDraft(activity, account, id, entry);
                activity.runOnUiThread(() -> {
                    if (owner.equals(account) && id.equals(draftId) && !dirty)
                        saveState.setText("已保存到本机");
                });
            } catch (Exception error) {
                activity.runOnUiThread(() -> {
                    if (!owner.equals(account)) return;
                    if (id.equals(draftId)) {
                        dirty = true;
                        saveState.setText("本机保存失败，离开前会重试");
                    }
                    toast("草稿保存失败，请检查手机存储空间");
                });
            }
        });
    }

    private void removeDraft(String account, String id) {
        submit(() -> {
            try {
                OfflineStore.saveExperienceDraft(activity, account, id, null);
                activity.runOnUiThread(() -> {
                    if (!owner.equals(account)) return;
                    drafts.remove(id);
                    if (screen == Screen.DRAFTS) openDrafts();
                });
            } catch (Exception error) {
                activity.runOnUiThread(() -> toast("无法删除本机草稿"));
            }
        });
    }

    private void previewPublication() {
        if (publishing || note == null) return;
        String raw = note.getText().toString();
        if (raw.trim().isEmpty()) {
            note.setError("先写一点面经内容");
            return;
        }
        flushDraft();
        hideKeyboard();
        String[] values = fieldsOf(raw);
        LinearLayout summary = column();
        summary.addView(text("发布后，登录用户可在广场看到这篇面经。", 14, false));
        EditText title = field("标题", 200);
        EditText company = field("公司（发布时必填）", 200);
        EditText position = field("岗位（选填）", 200);
        title.setText(values[0]);
        company.setText(values[1]);
        position.setText(values[2]);
        summary.addView(title);
        summary.addView(company);
        summary.addView(position);
        ScrollView scroll = new ScrollView(activity);
        scroll.addView(summary);
        AlertDialog dialog = new AlertDialog.Builder(activity).setTitle("确认发布").setView(scroll)
                .setNegativeButton("继续编辑", null).setPositiveButton("发布到广场", null).create();
        dialog.show();
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
            if (input(title).isEmpty()) { title.setError("请填写标题"); return; }
            if (input(company).isEmpty()) { company.setError("请填写公司"); return; }
            String id = draftId, account = owner;
            JSONObject payload = NativeWorkspace.object("draft_id", id, "title", input(title),
                    "company", input(company), "position", input(position), "note_text", raw);
            publishing = true;
            dialog.getButton(AlertDialog.BUTTON_POSITIVE).setEnabled(false);
            dialog.setCancelable(false);
            dialog.getButton(AlertDialog.BUTTON_NEGATIVE).setEnabled(false);
            actions.publish(payload, error -> {
                publishing = false;
                if (!owner.equals(account) || activity.isFinishing() || activity.isDestroyed()) {
                    dialog.dismiss();
                    return;
                }
                if (error != null) {
                    dialog.setCancelable(true);
                    dialog.getButton(AlertDialog.BUTTON_POSITIVE).setEnabled(true);
                    dialog.getButton(AlertDialog.BUTTON_NEGATIVE).setEnabled(true);
                    toast(error);
                    return;
                }
                dialog.dismiss();
                removeDraft(account, id);
                draftId = null;
                dirty = false;
                resetFilters.run();
                toast("面经已发布");
            });
        });
    }

    private static String[] fieldsOf(String raw) {
        String[] fields = {"", "", ""};
        String first = "";
        for (String line : raw.split("\\R")) {
            var match = FIELD.matcher(line);
            if (match.matches()) {
                int index = switch (match.group(1)) { case "标题" -> 0; case "公司" -> 1; default -> 2; };
                fields[index] = match.group(2).trim();
            } else if (first.isEmpty()) {
                first = line.replaceFirst("^\\s*#{1,6}\\s+", "").trim();
            }
        }
        if (fields[0].isEmpty()) fields[0] = first;
        if (fields[1].isEmpty()) {
            var company = COMPANY_IN_TITLE.matcher(fields[0]);
            if (company.find()) fields[1] = company.group(1);
        }
        for (int i = 0; i < fields.length; i++)
            if (fields[i].length() > 200) fields[i] = fields[i].substring(0, 200);
        return fields;
    }

    private final class FeedAdapter extends BaseAdapter {
        @Override public int getCount() { return posts.size(); }
        @Override public JSONObject getItem(int position) { return posts.get(position); }
        @Override public long getItemId(int position) { return position; }
        @Override public View getView(int position, View recycled, ViewGroup parent) {
            LinearLayout row;
            if (recycled == null) {
                row = new LinearLayout(activity);
                row.setOrientation(VERTICAL);
                row.setPadding(0, 0, 0, dp(8));
                LinearLayout card = column();
                card.setBackground(surface());
                card.setMinimumHeight(dp(ROW_DP - 8));
                card.addView(ellipsized(16, true, 2));
                card.addView(ellipsized(14, false, 1));
                card.addView(ellipsized(12, false, 1));
                row.addView(card, new LayoutParams(-1, -2));
            } else row = (LinearLayout) recycled;
            LinearLayout card = (LinearLayout) row.getChildAt(0);
            JSONObject post = getItem(position);
            ((TextView) card.getChildAt(0)).setText(NativeWorkspace.value(post, "title"));
            ((TextView) card.getChildAt(1)).setText(NativeWorkspace.join(post, "company", "position", "interview_round"));
            String date = NativeWorkspace.value(post, "interviewed_at");
            if (date.isEmpty()) date = NativeWorkspace.value(post, "created_at");
            try { date = OffsetDateTime.parse(date).atZoneSameInstant(CalendarProjection.DISPLAY_ZONE).format(DATE); }
            catch (java.time.DateTimeException error) { date = ""; }
            ArrayList<String> detail = new ArrayList<>();
            String author = NativeWorkspace.value(post, "author");
            if (!author.isEmpty()) detail.add(author);
            if (!date.isEmpty()) detail.add(date);
            int count = post.optInt("question_count");
            if (count > 0) detail.add(count + " 道问题");
            JSONArray tech = post.optJSONArray("technologies");
            if (tech != null) for (int i = 0; i < Math.min(2, tech.length()); i++) detail.add(tech.optString(i));
            ((TextView) card.getChildAt(2)).setText(String.join("  ·  ", detail));
            return row;
        }
    }

    private LinearLayout column() {
        LinearLayout view = new LinearLayout(activity);
        view.setOrientation(VERTICAL);
        view.setPadding(dp(16), dp(12), dp(16), dp(12));
        return view;
    }
    private EditText field(String hint, int limit) {
        EditText view = new EditText(activity);
        view.setTextSize(15);
        view.setSingleLine();
        view.setMinHeight(dp(48));
        view.setHint(hint);
        view.setFilters(new InputFilter[]{new InputFilter.LengthFilter(limit)});
        return view;
    }
    private TextView text(String value, int size, boolean title) {
        TextView view = new TextView(activity);
        view.setText(value);
        view.setTextSize(size);
        view.setTextColor(title ? INK : MUTED);
        view.setPadding(0, dp(2), 0, dp(4));
        if (title) view.setTypeface(null, Typeface.BOLD);
        return view;
    }
    private TextView ellipsized(int size, boolean title, int lines) {
        TextView view = text("", size, title);
        view.setMaxLines(lines);
        view.setEllipsize(android.text.TextUtils.TruncateAt.END);
        return view;
    }
    private GradientDrawable surface() {
        GradientDrawable drawable = new GradientDrawable();
        drawable.setColor(Color.WHITE);
        drawable.setCornerRadius(dp(16));
        drawable.setStroke(dp(1), LINE);
        return drawable;
    }
    private Button button(String label, NativeButtons.Role role) { return NativeButtons.make(activity, label, role); }
    private static String input(EditText field) { return field.getText().toString().trim(); }
    private int dp(int value) { return Math.round(value * getResources().getDisplayMetrics().density); }
    private void toast(String value) { android.widget.Toast.makeText(activity, value, android.widget.Toast.LENGTH_SHORT).show(); }
    private void hideKeyboard() {
        activity.getSystemService(InputMethodManager.class).hideSoftInputFromWindow(getWindowToken(), 0);
    }
}
