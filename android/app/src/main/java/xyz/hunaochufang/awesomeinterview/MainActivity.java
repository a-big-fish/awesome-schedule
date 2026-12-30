package xyz.hunaochufang.awesomeinterview;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.AlarmManager;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.Bitmap;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.content.res.ColorStateList;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.SystemClock;
import android.provider.Settings;
import android.graphics.Typeface;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.WindowInsets;
import android.webkit.CookieManager;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;
import android.window.OnBackInvokedDispatcher;
import android.text.method.ScrollingMovementMethod;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.time.OffsetDateTime;
import java.time.LocalDate;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;

public final class MainActivity extends Activity {
    @Override protected void attachBaseContext(android.content.Context base) {
        // The current product provides Chinese UI; localize native dialogs as well.
        android.content.res.Configuration config = new android.content.res.Configuration(base.getResources().getConfiguration());
        config.setLocales(new android.os.LocaleList(java.util.Locale.SIMPLIFIED_CHINESE));
        super.attachBaseContext(base.createConfigurationContext(config));
    }
    private static final String ORIGIN = BuildConfig.SERVER_ORIGIN;
    private static final String BASE = "/my-schedule";
    private static final int UNLOCK_REQUEST = 11;
    private static final int NOTICE_REQUEST = 12;
    private static final int DOWNLOAD_REQUEST = 13;
    private static final int PAGE_IMAGE_REQUEST = 14;
    private static final int EXPORT_PDF_REQUEST = 15;
    private static final int NATIVE_UPLOAD_REQUEST = 16;
    private static final int VOICE_MIC_REQUEST = 22;
    private static final int CALENDAR_TAB = 0, ADD_TAB = 1, EXPERIENCES_TAB = 2, ACCOUNT_TAB = 3;
    private static final String ACCEPTANCE_OWNER = "3f1d6a52-8f4e-4b57-9a11-2c6d0e5b7a90";
    private static final String ACCEPTANCE_SESSION = "synthetic-session-a";
    private static final String ACCEPTANCE_CSRF = "synthetic-csrf-a";
    private static final String ACCEPTANCE_KEY = "synthetic-personal-key-0001";

    private NativeQuickRecord quickRecord;
    private NativeAccountScreen accountScreen;
    private NativeAuthScreen authScreen;
    private LinearLayout voiceEntry;
    private NativeVoiceButton addVoiceButton;
    private NativeVoiceButton voiceFab;
    private NativeVoiceCapture voiceCapture;
    private LocalSpeechRecognizer localSpeech;
    private BaiduVoiceClient baiduVoice;
    private volatile PcmRecorder voiceSession;
    private long voiceStarted;
    private String voiceTrace;
    private String voiceGlmOwner;
    private boolean voiceForceLocal;
    private final Runnable voiceLevelTick = new Runnable() {
        @Override public void run() {
            PcmRecorder session = voiceSession;
            if (session == null || !voiceCapture.isActive()) return;
            voiceCapture.setLevel(session.level());
            if (!session.finished.isDone()) syncHandler.postDelayed(this, 60);
        }
    };
    private final ExecutorService executor = Executors.newSingleThreadExecutor();
    private final ExecutorService localWrites = Executors.newSingleThreadExecutor();
    private final ExecutorService voiceNetwork = Executors.newSingleThreadExecutor();
    private NativeNoteImages noteImages;
    private final Object nativeStateLock = new Object();
    private final NativePerformance performance = new NativePerformance(ORIGIN);
    private TextView offline;
    private LinearLayout navigation;
    private View myUpdateBadge;
    private NativeAppUpdate appUpdate;
    private NativeDashboard dashboard;
    private NativeEventScreen eventScreen;
    private View glmNotice;
    private NativeExportScreen exportScreen;
    private NativeExperienceList experienceList;
    private NativeExperienceHub experienceHub;
    private NativeWorkspace workspace;
    private NativeResume resume;
    private String nativeUploadPath;
    private java.util.function.Consumer<JSONObject> nativeUploadResult;
    private boolean administrator;
    private int workspaceGeneration;
    private boolean workspaceBusy;
    private int experienceGeneration;
    private String exportExperienceId;
    private int exportGeneration;
    private final TextView[] tabs = new TextView[4];
    private volatile JSONObject currentSnapshot;
    private volatile String sessionCsrf;
    private volatile String sessionCookie;
    private volatile String sessionOwner;
    private int activeTab = CALENDAR_TAB;
    private boolean initialHomePending = true;
    private Button retry;
    private String downloadUrl;
    private long lastSyncAttempt;
    private final AtomicBoolean snapshotSyncQueued = new AtomicBoolean();
    private final AtomicBoolean snapshotRefreshPending = new AtomicBoolean();
    private final AtomicBoolean fullNativeRefresh = new AtomicBoolean();
    private final AtomicBoolean resumePendingNow = new AtomicBoolean();
    private final AtomicBoolean baguSyncQueued = new AtomicBoolean();
    private final AtomicBoolean baguSyncPending = new AtomicBoolean();
    private record CalendarRevision(String cookie, String value) {}
    private volatile CalendarRevision notifiedCalendarRevision;
    private volatile CalendarRevision appliedCalendarRevision;
    private CalendarRevision retriedCalendarRevision;
    private boolean calendarForeground;
    private boolean offlineUnlockOffered;
    private boolean offlineVisible;
    private String pendingEventId;
    private String failedEventOperation;
    private PendingSave pendingSave;
    /** True while a post-login /session owner check is in flight; saves are blocked until it settles. */
    private volatile boolean pendingSaveChecking;
    /** Debug acceptance only: keeps the no-snapshot fixture from being refilled by the background job. */
    private boolean acceptanceHoldSync;

    /** An unsaved form/action waiting for a fresh login; never auto-submitted after login. */
    private record PendingSave(String owner, boolean formOpen, String saveLabel) { }

    /** Clears both the unsaved draft marker and the owner-check latch in one place. */
    private void clearPendingSave() {
        pendingSave = null;
        pendingSaveChecking = false;
    }

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().setStatusBarColor(Color.rgb(246, 248, 252));
        getWindow().setNavigationBarColor(Color.WHITE);
        getWindow().getDecorView().setSystemUiVisibility(
                View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
        if (Build.VERSION.SDK_INT >= 30) getWindow().setDecorFitsSystemWindows(false);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Color.WHITE);
        root.setOnApplyWindowInsetsListener((view, insets) -> {
            int left = 0, right = 0;
            int top;
            int bottom;
            if (Build.VERSION.SDK_INT >= 30) {
                android.graphics.Insets bars = insets.getInsets(
                        WindowInsets.Type.statusBars() | WindowInsets.Type.navigationBars() |
                                WindowInsets.Type.displayCutout());
                left = bars.left;
                right = bars.right;
                top = bars.top;
                bottom = Math.max(bars.bottom, insets.getInsets(WindowInsets.Type.ime()).bottom);
                if (navigation != null && ((eventScreen != null && eventScreen.getVisibility() == View.VISIBLE)
                        || (experienceHub != null && experienceHub.getVisibility() == View.VISIBLE))) {
                    boolean editing = eventScreen.getVisibility() == View.VISIBLE || experienceHub.isEditing();
                    boolean keyboard = insets.isVisible(WindowInsets.Type.ime());
                    boolean recording = voiceCapture != null && voiceCapture.isActive();
                    navigation.setVisibility(recording || editing && keyboard ? View.GONE : View.VISIBLE);
                    if (addVoiceButton != null && eventScreen.getVisibility() == View.VISIBLE)
                        addVoiceButton.setVisibility(!keyboard && eventScreen.editingEventId() == null
                                ? View.VISIBLE : View.GONE);
                    if (voiceFab != null) {
                        if (keyboard) voiceFab.setVisibility(View.GONE);
                        else updateVoiceFab();
                    }
                }
            } else {
                // Before API 30 the decor already fits content inside system bars.
                top = 0;
                bottom = 0;
            }
            view.setPadding(left, top, right, bottom);
            return insets;
        });
        setContentView(root);
        FrameLayout content = new FrameLayout(this);
        root.addView(content, new LinearLayout.LayoutParams(-1, 0, 1));
        CookieManager.getInstance().setAcceptCookie(true);
        noteImages = new NativeNoteImages(this, ORIGIN, () -> NativeWorkspace.value(currentSnapshot, "user_id"));
        dashboard = new NativeDashboard(this, noteImages, new NativeDashboard.Actions() {
            @Override public void toggleNavigation() {
                setCalendarBars(navigation.getVisibility() != View.VISIBLE);
            }
            @Override public void createAt(LocalDate day, int startMinute, int endMinute) {
                if (dashboard.showingDemo()) { showNativeAuth("login"); return; }
                activeTab = ADD_TAB;
                failedEventOperation = null;
                updateNavigation();
                eventScreen.showNewAt(day, startMinute, endMinute);
                showEventScreen();
            }
            @Override public void createTodo(LocalDate date) { promptCreateTodo(date); }
            @Override public void completeTodo(String id, boolean completed) { writeTodo("completion", id, null, null, completed); }
            @Override public void openIdeas() { showIdeas(false); }
            @Override public void deleteTodo(String id, String title) {
                new AlertDialog.Builder(MainActivity.this)
                        .setTitle("删除待办？")
                        .setMessage(title)
                        .setNegativeButton("取消", null)
                        .setPositiveButton("删除", (dialog, which) -> writeTodo("delete", id, null, null, false))
                        .show();
            }
            @Override public void openEvent(String id) {
                activeTab = CALENDAR_TAB;
                updateNavigation();
                showEventFromSnapshot(id);
            }
            @Override public void reschedule(String id, java.time.ZonedDateTime start, java.time.ZonedDateTime end) {
                rescheduleEvent(id, start, end);
            }
            @Override public void setPriority(String id, int priority) {
                setEventPriority(id, priority);
            }
        });
        dashboard.setVisibility(View.GONE);
        content.addView(dashboard, new FrameLayout.LayoutParams(-1, -1));
        eventScreen = new NativeEventScreen(this, noteImages, new NativeEventScreen.Actions() {
            @Override public void openSeries(String id, boolean edit) { showEventFromSnapshot(id, edit); }
            @Override public void save(String id, JSONObject payload, JSONObject original) {
                writeEventRequest(id == null ? "POST" : "PUT", id, payload, original);
            }
            @Override public void parse(String rawText) { parseInvitation(rawText); }
            @Override public void delete(String id) { confirmDeleteEvent(id); }
            @Override public void complete(String id, boolean completed, String note) {
                writeEventRequest("COMPLETE", id, NativeWorkspace.object("completed", completed,
                        "completion_note", note));
            }
            @Override public void uploadImage(android.net.Uri uri, java.util.function.Consumer<String> result) {
                String owner = NativeWorkspace.value(currentSnapshot, "user_id");
                submit(executor, () -> {
                    String marker = null;
                    try { marker = uploadCompletionImage(uri, owner); }
                    catch (Exception ignored) { /* Report inline without logging the private URI. */ }
                    String uploaded = marker;
                    runOnUiThread(() -> result.accept(owner.equals(NativeWorkspace.value(currentSnapshot, "user_id"))
                            ? uploaded : null));
                });
            }
            @Override public void resolve(String id, String action, java.time.ZonedDateTime end) {
                JSONObject snapshot = currentSnapshot;
                if (snapshot == null) return;
                JSONObject command = NativeWorkspace.object("action", action, "event_id", id);
                if (end != null) try {command.put("end_at", end.toOffsetDateTime().toString());}
                catch (org.json.JSONException error) {throw new IllegalStateException(error);}
                sendCalendarCommand(snapshot.optString("user_id"), java.util.UUID.randomUUID().toString(),
                        command, id, null);
            }
            @Override public void openResume() {resume.open(() -> pickNativeFile(BASE + "/resume", resume::updated));}
            @Override public void back() {
                failedEventOperation = null;
                activeTab = CALENDAR_TAB;
                updateNavigation();
                showNative(true);
            }
            @Override public java.time.LocalTime workTime(boolean starting) {
                JSONObject snapshot = currentSnapshot;
                JSONObject profile = snapshot == null ? null : snapshot.optJSONObject("profile");
                return NativeDashboard.workTime(profile, starting ? "workday_start" : "workday_end",
                        starting ? "08:00" : "18:00");
            }
        });
        eventScreen.setVisibility(View.GONE);
        content.addView(eventScreen, new FrameLayout.LayoutParams(-1, -1));
        exportScreen = new NativeExportScreen(this, new NativeExportScreen.Actions() {
            @Override public void refresh() { loadExportPdf(); }
            @Override public void savePage() { saveExportPage(); }
            @Override public void savePdf() { saveExportPdf(); }
            @Override public void back() { leaveExport(); }
        });
        exportScreen.setVisibility(View.GONE);
        content.addView(exportScreen, new FrameLayout.LayoutParams(-1, -1));
        resume = new NativeResume(this, executor, ORIGIN, () -> currentSnapshot);
        workspace = new NativeWorkspace(this, new NativeWorkspace.Actions() {
            @Override public void request(String method, String path, Object body,
                                          java.util.function.Consumer<JSONObject> received) {
                workspaceRequest(method, path, body, received);
            }
            @Override public void openEvent(String id) {showEventFromSnapshot(id);}
            @Override public void openResume() {resume.open(() -> pickNativeFile(BASE + "/resume", resume::updated));}
            @Override public void exportPdf(String id, String title) {showNativeExport(id);}
            @Override public void exportMarkdown(String id, String title) {
                downloadUrl = ORIGIN + NativeWorkspace.EXPERIENCES + "/" + Uri.encode(id) + "/export.md";
                Intent save = new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                        .setType("text/markdown").putExtra(Intent.EXTRA_TITLE, title + ".md");
                startActivityForResult(save, DOWNLOAD_REQUEST);
            }
            @Override public void shareMarkdown(String id, String title) {shareNativeMarkdown(id, title);}
            @Override public JSONObject snapshot() {return currentSnapshot;}
            @Override public void importFile(String path, java.util.function.Consumer<JSONObject> received) {
                pickNativeFile(path, received);
            }
            @Override public void experiencesChanged() {experienceList.reload();}
            @Override public void profileChanged(JSONObject profile) {
                executor.execute(() -> {
                    JSONObject base = currentSnapshot;
                    if (base == null || !base.optString("user_id").equals(profile.optString("user_id"))) return;
                    try {
                        synchronized (nativeStateLock) {
                            JSONObject current = currentSnapshot;
                            if (current == null || !base.optString("user_id").equals(current.optString("user_id"))) return;
                            persistNative(new JSONObject(current.toString()).put("profile", profile));
                        }
                    } catch (Exception error) {syncSnapshot(true);}
                });
            }
        });
        experienceList = new NativeExperienceList(this, new NativeExperienceList.Actions() {
            @Override public void detail(String id) {
                showExperienceHub();
                experienceHub.openDetail(NativeWorkspace.API + "/experiences/" + Uri.encode(id),
                        () -> workspace.experience(id), MainActivity.this::showExperienceList);
            }
            @Override public void edit(String id) { workspace.experience(id); }
            @Override public void export(String id) { showNativeExport(id); }
            @Override public void create() { showExperienceHub(); experienceHub.newNote(); }
            @Override public void plaza() { showExperienceHub(); }
            @Override public void load(String query, String visibility, String order, int page) {
                loadExperiencePage(query, visibility, order, page);
            }
        });
        experienceList.setVisibility(View.GONE);
        content.addView(experienceList, new FrameLayout.LayoutParams(-1, -1));
        experienceHub = new NativeExperienceHub(this, new NativeExperienceHub.Actions() {
            @Override public void list(String path, java.util.function.Consumer<JSONObject> success,
                                       java.util.function.Consumer<String> failure) {
                if (path.startsWith(NativeWorkspace.API + "/experiences/"))
                    workspaceRequest("GET", path, null, success, failure);
                else loadPlazaPage(path, success, failure);
            }
            @Override public void publish(JSONObject note, java.util.function.Consumer<String> completion) {
                if (workspaceBusy) { completion.accept("有请求正在处理，请稍后重试"); return; }
                workspaceRequest("POST", NativeWorkspace.API + "/experiences/publish-note", note, result -> {
                    completion.accept(null);
                    syncSnapshot(true);
                }, completion);
            }
            @Override public void own() {
                showExperienceList();
                experienceList.reload();
            }
            @Override public void baguList(String path, NativeBaguStore.PageRequest request,
                                           java.util.function.Consumer<NativeBaguStore.PageResult> success,
                                           java.util.function.Consumer<String> failure) {
                loadBaguPage(path, request, success, failure);
            }
            @Override public void baguWrite(String method, String path, JSONObject body,
                                            java.util.function.Consumer<JSONObject> success,
                                            java.util.function.Consumer<String> failure) {
                baguRequest(method, path, body, success, failure);
            }
            @Override public void baguFavorite(String owner, JSONObject card, boolean marked,
                                               java.util.function.Consumer<Boolean> complete) {
                saveBaguFavorite(owner, card, marked, complete);
            }
            @Override public void screenChanged() {
                if (isDestroyed() || experienceHub == null) return;
                updateVoiceFab();
            }
        }, localWrites);
        experienceHub.setVisibility(View.GONE);
        content.addView(experienceHub, new FrameLayout.LayoutParams(-1, -1));
        accountScreen = new NativeAccountScreen(this, new NativeAccountScreen.Actions() {
            @Override public void saveProfile(String nickname, String start, String end,
                                              java.util.function.Consumer<JSONObject> saved,
                                              java.util.function.Consumer<String> failed) {
                if (!hasSessionCookie(CookieManager.getInstance().getCookie(ORIGIN))) {
                    failed.accept("请先登录，再保存设置");
                    return;
                }
                if (workspaceBusy) {
                    failed.accept("正在处理其他请求，请稍后重试");
                    return;
                }
                JSONObject body = NativeWorkspace.object("display_name", nickname,
                        "workday_start", start, "workday_end", end);
                workspaceRequest("PUT", NativeWorkspace.API + "/profile", body, profile -> {
                    JSONObject base = currentSnapshot;
                    if (base == null || !base.optString("user_id").equals(profile.optString("user_id"))) { saved.accept(profile); return; }
                    try {
                        JSONObject updated = new JSONObject(base.toString()).put("profile", profile);
                        synchronized (nativeStateLock) {
                            currentSnapshot = updated;
                            OfflineStore.save(MainActivity.this, updated);
                        }
                        dashboard.setSnapshot(updated);
                    } catch (Exception error) {syncSnapshot(true);}
                    saved.accept(profile);
                }, failed);
            }
            @Override public void syncNow() {
                syncSnapshot(true);
                Toast.makeText(MainActivity.this, "正在同步…", Toast.LENGTH_SHORT).show();
            }
            @Override public void pendingChanges() { showPendingChanges(); }
            @Override public void clearCache() { confirmClearCache(); }
            @Override public void openModels() { showModelSettings(); }
            @Override public void login() { showNativeAuth("login"); }
            @Override public void logout() { confirmLogout(); }
            @Override public void calendarOptions(boolean showCompleted) { dashboard.applyShowsCompleted(showCompleted); }
            @Override public void openIdeas() { showIdeas(false); }
            @Override public void weekTodos() {
                activeTab = CALENDAR_TAB;
                updateNavigation();
                showNative(false);
            }
            @Override public void interviews() {
                workspace.interviews(currentSnapshot, LocalDate.now(CalendarProjection.DISPLAY_ZONE));
            }
            @Override public void deviceStatus() { showDeviceStatus(); }
            @Override public void admin() { workspace.admin("all"); }
            @Override public void reminderChanged(boolean enabled) {
                ReminderScheduler.setEnabled(MainActivity.this, enabled);
                JSONObject snapshot = currentSnapshot;
                executor.execute(() -> {
                    try {
                        if (enabled && snapshot != null) ReminderScheduler.reschedule(MainActivity.this, snapshot);
                        else ReminderScheduler.cancelAll(MainActivity.this);
                    } catch (Exception error) {
                        android.util.Log.w("ReminderScheduler", "Could not apply the reminder switch", error);
                    }
                });
                Toast.makeText(MainActivity.this, enabled ? "已开启日程提醒" : "已关闭日程提醒",
                        Toast.LENGTH_SHORT).show();
            }
            @Override public void notificationPermission() {
                if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)
                        != PackageManager.PERMISSION_GRANTED) {
                    requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, NOTICE_REQUEST);
                    return;
                }
                startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                        Uri.parse("package:" + getPackageName())));
            }
            @Override public void dailyStats(java.util.function.Consumer<JSONObject> loaded,
                                             java.util.function.Consumer<String> failed) {
                if (!hasSessionCookie(CookieManager.getInstance().getCookie(ORIGIN))) {
                    failed.accept("请先登录后查看统计");
                    return;
                }
                if (workspaceBusy) {
                    failed.accept("正在处理其他请求，请稍后重试");
                    return;
                }
                workspaceRequest("GET", NativeWorkspace.API + "/stats/daily?days=30", null, loaded, failed);
            }
        });
        accountScreen.view().setVisibility(View.GONE);
        content.addView(accountScreen.view(), new FrameLayout.LayoutParams(-1, -1));
        offline = new TextView(this);
        offline.setTextColor(Color.rgb(25, 40, 70));
        offline.setTextSize(15);
        offline.setPadding(24, 24, 24, 24);
        offline.setMovementMethod(ScrollingMovementMethod.getInstance());
        offline.setVisibility(View.GONE);
        content.addView(offline, new FrameLayout.LayoutParams(-1, -1));
        voiceEntry = new LinearLayout(this);
        voiceEntry.setOrientation(LinearLayout.HORIZONTAL);
        voiceEntry.setGravity(Gravity.CENTER);
        voiceEntry.setPadding(dp(18), 0, dp(18), 0);
        GradientDrawable voiceShape = new GradientDrawable();
        voiceShape.setColor(Color.WHITE);
        voiceShape.setCornerRadius(dp(28));
        voiceShape.setStroke(dp(1), Color.rgb(215, 226, 231));
        voiceEntry.setBackground(new android.graphics.drawable.RippleDrawable(
                ColorStateList.valueOf(0x28007A7F), voiceShape, null));
        voiceEntry.setElevation(dp(8));
        voiceEntry.setClickable(true);
        voiceEntry.setFocusable(true);
        voiceEntry.setContentDescription("按住说话，松开后编辑日程");
        android.widget.ImageView voiceIcon = new android.widget.ImageView(this);
        voiceIcon.setImageResource(R.drawable.ic_mic);
        voiceEntry.addView(voiceIcon, new LinearLayout.LayoutParams(dp(22), dp(22)));
        TextView voiceLabel = new TextView(this);
        voiceLabel.setText("按住说话，新建日程");
        voiceLabel.setTextSize(16);
        voiceLabel.setTextColor(Color.rgb(0, 122, 127));
        voiceLabel.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        LinearLayout.LayoutParams voiceLabelParams = new LinearLayout.LayoutParams(-2, -2);
        voiceLabelParams.leftMargin = dp(9);
        voiceEntry.addView(voiceLabel, voiceLabelParams);
        FrameLayout.LayoutParams voiceParams = new FrameLayout.LayoutParams(-1, dp(56), Gravity.BOTTOM);
        voiceParams.setMargins(dp(16), 0, dp(16), dp(12));
        content.addView(voiceEntry, voiceParams);
        voiceEntry.setVisibility(View.GONE);
        localSpeech = new LocalSpeechRecognizer(getAssets());
        baiduVoice = new BaiduVoiceClient(ORIGIN, (cookie, trace) -> currentCsrf(cookie, 1500, trace), performance);
        voiceCapture = new NativeVoiceCapture(this, content, new NativeVoiceCapture.Host() {
            @Override public void onReleased() {
                navigation.setVisibility(View.VISIBLE);
                updateVoiceFab();
                finishVoiceInput();
            }
            @Override public void onCancelled() {
                cancelVoiceInput();
                navigation.setVisibility(View.VISIBLE);
                updateVoiceFab();
                Toast.makeText(MainActivity.this, "已取消语音输入", Toast.LENGTH_SHORT).show();
            }
        });
        voiceEntry.setOnTouchListener((view, event) -> {
            switch (event.getActionMasked()) {
                case MotionEvent.ACTION_DOWN:
                    startVoiceCapture(event.getRawY());
                    return true;
                case MotionEvent.ACTION_MOVE:
                    voiceCapture.move(event.getRawY());
                    return true;
                case MotionEvent.ACTION_UP:
                    releaseVoiceCapture();
                    return true;
                case MotionEvent.ACTION_CANCEL:
                    cancelVoiceInput();
                    navigation.setVisibility(View.VISIBLE);
                    return true;
                default:
                    return false;
            }
        });
        voiceEntry.setOnClickListener(view -> {
            if (!voiceCapture.isActive()) openQuickRecord("", null);
        });
        addVoiceButton = new NativeVoiceButton(eventScreen.editorArea(), new NativeVoiceButton.Capture() {
            @Override public boolean start(float y) { return startVoiceCapture(y); }
            @Override public void move(float y) { voiceCapture.move(y); }
            @Override public void finish() { releaseVoiceCapture(); }
            @Override public void cancel() {
                cancelVoiceInput();
                navigation.setVisibility(View.VISIBLE);
            }
        });
        addVoiceButton.setOnClickListener(view -> openQuickRecord("", null));
        // Floating voice entry for the experience and account tabs; the calendar keeps its wide bar.
        voiceFab = new NativeVoiceButton(content, new NativeVoiceButton.Capture() {
            @Override public boolean start(float y) { return startVoiceCapture(y); }
            @Override public void move(float y) { voiceCapture.move(y); }
            @Override public void finish() { releaseVoiceCapture(); }
            @Override public void cancel() {
                cancelVoiceInput();
                navigation.setVisibility(View.VISIBLE);
                updateVoiceFab();
            }
        }, "voice_fab", 0f, 1f);
        voiceFab.setElevation(dp(8));
        voiceFab.setOnClickListener(view -> openQuickRecord("", null));
        authScreen = new NativeAuthScreen(this, new NativeAuthScreen.Actions() {
            @Override public void submit(NativeAuthScreen.Mode mode, String identifier, String password,
                                         String confirm, String invite, boolean remember,
                                         java.util.function.Consumer<String> success,
                                         java.util.function.Consumer<String> failure) {
                submitNativeAuth(mode, identifier, password, confirm, invite, remember, success, failure);
            }
            @Override public void close() { hideAuthScreen(); }
        });
        content.addView(authScreen.view(), new FrameLayout.LayoutParams(-1, -1));
        retry = NativeButtons.make(this, "重试连接", NativeButtons.Role.PRIMARY);
        retry.setVisibility(View.GONE);
        retry.setOnClickListener(v -> retryConnection());
        root.addView(retry);
        navigation = new LinearLayout(this);
        navigation.setGravity(Gravity.CENTER);
        navigation.setPadding(dp(8), dp(4), dp(8), dp(4));
        navigation.setBackgroundColor(Color.WHITE);
        navigation.setElevation(dp(8));
        String[] labels = {"日程表", "添加", "面经", "我的"};
        int[] icons = {R.drawable.nav_calendar, R.drawable.nav_add,
                R.drawable.nav_notes, R.drawable.nav_profile};
        for (int i = 0; i < tabs.length; i++) {
            final int index = i;
            TextView tab = new TextView(this);
            tab.setText(labels[i]);
            tab.setTextSize(11);
            tab.setGravity(Gravity.TOP | Gravity.CENTER_HORIZONTAL);
            tab.setPadding(0, dp(6), 0, 0);
            tab.setCompoundDrawablesWithIntrinsicBounds(0, icons[i], 0, 0);
            tab.setCompoundDrawablePadding(dp(1));
            tab.setIncludeFontPadding(false);
            tab.setMinHeight(dp(52));
            tab.setClickable(true);
            tab.setFocusable(true);
            tab.setOnClickListener(v -> selectTab(index));
            tabs[i] = tab;
            LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(0, dp(52), 1);
            params.setMargins(dp(2), 0, dp(2), 0);
            if (i == ACCOUNT_TAB) {
                FrameLayout item = new FrameLayout(this);
                item.addView(tab, new FrameLayout.LayoutParams(-1, -1));
                myUpdateBadge = NativeAccountScreen.updateBadge(this);
                FrameLayout.LayoutParams badge = new FrameLayout.LayoutParams(dp(8), dp(8),
                        Gravity.TOP | Gravity.CENTER_HORIZONTAL);
                badge.topMargin = dp(7);
                myUpdateBadge.setTranslationX(dp(15));
                item.addView(myUpdateBadge, badge);
                navigation.addView(item, params);
            } else {
                navigation.addView(tab, params);
            }
        }
        appUpdate = new NativeAppUpdate(this, this::renderAppUpdate,
                () -> accountScreen.view().getVisibility() == View.VISIBLE);
        renderAppUpdate();
        updateNavigation();
        navigation.setVisibility(View.GONE);
        root.addView(navigation);
        if (Build.VERSION.SDK_INT >= 33) {
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                    OnBackInvokedDispatcher.PRIORITY_DEFAULT, this::handleBack);
        }
        String eventId = getIntent().getStringExtra("event_id");
        if (eventId != null) {
            initialHomePending = false;
            activeTab = CALENDAR_TAB;
            pendingEventId = eventId;
            updateNavigation();
        }
        if (BuildConfig.DEBUG && showAcceptanceFixture(getIntent().getStringExtra("acceptance_screen"))) return;
        initialHomePending = false;
        executor.execute(() -> LauncherEntries.publish(getApplicationContext()));
        boolean openedEntry = openLauncherEntry(getIntent());
        if (!openedEntry) showNative(true);
        if (hasSessionCookie(CookieManager.getInstance().getCookie(ORIGIN))) syncSnapshot(true);
        else if (!openedEntry && OfflineStore.hasData(this)) displayOffline();
    }

    private void showNativeAuth(String mode) {
        NativeAuthScreen.Mode next = "register".equals(mode) ? NativeAuthScreen.Mode.REGISTER
                : "forgot-password".equals(mode) ? NativeAuthScreen.Mode.FORGOT
                : "reset-password".equals(mode) ? NativeAuthScreen.Mode.RESET : NativeAuthScreen.Mode.LOGIN;
        cancelVoiceInput();
        navigation.setVisibility(View.GONE);
        if (voiceEntry != null) voiceEntry.setVisibility(View.GONE);
        if (voiceFab != null) voiceFab.setVisibility(View.GONE);
        authScreen.view().bringToFront();
        authScreen.open(next);
    }

    private void hideAuthScreen() {
        if (!authScreen.showing()) return;
        authScreen.close();
        navigation.setVisibility(View.VISIBLE);
        updateVoiceFab();
        if (pendingSave != null && pendingSave.formOpen() && eventScreen.getVisibility() == View.VISIBLE) {
            // The unsaved form stays behind the login page; backing out of login must not discard it.
            pendingSaveChecking = false;
            Toast.makeText(this, "尚未登录，当前修改仍未保存", Toast.LENGTH_LONG).show();
            return;
        }
        clearPendingSave();
        if (activeTab == ACCOUNT_TAB) showAccountScreen();
        else if (activeTab == EXPERIENCES_TAB) showExperienceHub();
        else showNative(true);
    }

    /** Runs the unchanged server form flow, then stores or clears the remembered sign-in. */
    private void submitNativeAuth(NativeAuthScreen.Mode mode, String identifier, String password,
                                  String confirm, String invite, boolean remember,
                                  java.util.function.Consumer<String> success,
                                  java.util.function.Consumer<String> failure) {
        boolean register = mode == NativeAuthScreen.Mode.REGISTER;
        boolean forgot = mode == NativeAuthScreen.Mode.FORGOT;
        boolean reset = mode == NativeAuthScreen.Mode.RESET;
        String path = register ? "register" : forgot ? "forgot-password" : reset ? "reset-password" : "login";
        String trace = NativePerformance.traceId();
        executor.execute(() -> {
            try {
                JSONObject config = authForm("/auth/form-config", null, trace);
                String data = "csrf_token=" + formValue(config.getString("csrf_token")) + "&" +
                        (reset ? "token=" : register || forgot ? "email=" : "identifier=") + formValue(identifier);
                if (!forgot) data += "&password=" + formValue(password);
                if (register || reset) data += "&password_confirm=" + formValue(confirm);
                if (register) data += "&invite_code=" + formValue(invite);
                JSONObject reply = authForm("/auth/" + path, data, trace);
                if (reply.has("next")) {
                    sessionCsrf = null;
                    boolean keep = mode == NativeAuthScreen.Mode.LOGIN && remember;
                    boolean clear = mode == NativeAuthScreen.Mode.LOGIN && !remember;
                    runOnUiThread(() -> {
                        PendingSave pending = pendingSave;
                        if (keep) rememberSignIn(identifier, password);
                        else if (clear) NativeCredentialStore.clear(this);
                        authScreen.close();
                        navigation.setVisibility(View.VISIBLE);
                        if (pending != null) {
                            // Verify who actually signed in BEFORE syncing a snapshot or allowing a save.
                            // A draft from the expired account must never be queued against account B.
                            pendingSaveChecking = true;
                            // Do not expose the previous account's cached snapshot while the signed-in
                            // owner is still unverified; finishLoginSync() restores the right one.
                            currentSnapshot = null;
                            dashboard.setSnapshot(null);
                            if (BuildConfig.DEBUG) android.util.Log.i("OfflineState",
                                    "post-login owner check started; saves blocked until verified");
                            verifyPendingSave(pending);
                            return;
                        }
                        if (activeTab != ADD_TAB || eventScreen.getVisibility() != View.VISIBLE) {
                            activeTab = CALENDAR_TAB;
                            updateNavigation();
                            showNative(true);
                            dashboard.showToday();
                        }
                        finishLoginSync();
                    });
                } else {
                    String message = reply.optString("detail", reset ? "密码已更新，请重新登录"
                            : forgot ? "如果邮箱已注册，重置邮件已发送" : "请求完成");
                    runOnUiThread(() -> success.accept(message));
                }
            } catch (Exception error) {
                String message = error.getMessage();
                runOnUiThread(() -> failure.accept(message == null || message.isEmpty() ? "请求失败，请稍后重试" : message));
            }
        });
    }

    /** Starts foreground/background sync once login (and any owner check) has settled. */
    private void finishLoginSync() {
        resumePendingNow.set(true);
        syncSnapshot(true);
        startBackgroundSync();
        startForegroundCalendar();
    }

    /**
     * After a login triggered by an unsaved edit, confirm which account actually signed in before
     * any snapshot sync or save. The form is never submitted automatically; the same account sees a
     * reminder to tap save again, while a different or unverifiable account drops the old draft.
     */
    private void verifyPendingSave(PendingSave pending) {
        String cookie = CookieManager.getInstance().getCookie(ORIGIN);
        if (!hasSessionCookie(cookie)) {
            // No readable session: fail closed rather than leaving the save latch stuck.
            runOnUiThread(() -> onPendingSaveLogin(pending, cookie, "", false));
            return;
        }
        executor.execute(() -> {
            try {
                JSONObject session = readNativeJson("/api/mobile/v1/session", cookie, NativePerformance.traceId());
                String owner = session.optString("user_id", "");
                runOnUiThread(() -> onPendingSaveLogin(pending, cookie, owner, true));
            } catch (Exception error) {
                runOnUiThread(() -> onPendingSaveLogin(pending, cookie, "", false));
            }
        });
    }

    private void onPendingSaveLogin(PendingSave pending, String cookie, String owner, boolean verified) {
        if (isFinishing() || isDestroyed()) return;
        if (pendingSave != pending) {
            // The draft was cancelled or superseded while checking; never write under an unknown owner.
            if (pendingSave == null) pendingSaveChecking = false;
            finishLoginSync();
            return;
        }
        if (!java.util.Objects.equals(cookie, CookieManager.getInstance().getCookie(ORIGIN))) {
            // The session changed mid-check (another login/cookie replaced it): fail closed, release
            // the latch, drop the form and never let the old draft be saved into the new session.
            if (BuildConfig.DEBUG) android.util.Log.i("OfflineState",
                    "post-login session changed mid-check: draft dropped, not queued");
            clearPendingSave();
            currentSnapshot = null;
            dashboard.setSnapshot(null);
            activeTab = CALENDAR_TAB;
            updateNavigation();
            showNative(true);
            Toast.makeText(this, OfflineSavePolicy.SESSION_CHANGED_MESSAGE, Toast.LENGTH_LONG).show();
            finishLoginSync();
            return;
        }
        boolean formOpen = pending.formOpen() && eventScreen.getVisibility() == View.VISIBLE;
        boolean sameOwner = OfflineSavePolicy.ownerConfirmed(verified, pending.owner(), owner);
        clearPendingSave();
        if (!verified || !sameOwner) {
            // Fail closed: drop the draft/action instead of retaining something that could later be
            // saved against the current snapshot (possibly the other account).
            if (BuildConfig.DEBUG) android.util.Log.i("OfflineState", verified
                    ? "post-login owner mismatch: draft dropped, not queued"
                    : "post-login owner unverified: draft dropped, not queued");
            currentSnapshot = null;
            dashboard.setSnapshot(null);
            activeTab = CALENDAR_TAB;
            updateNavigation();
            showNative(true);
            if (!verified) {
                new AlertDialog.Builder(this).setTitle("无法确认登录账号")
                        .setMessage(formOpen ? OfflineSavePolicy.UNVERIFIED_FORM_MESSAGE
                                : OfflineSavePolicy.UNVERIFIED_ACTION_MESSAGE)
                        .setPositiveButton("知道了", null).show();
            } else {
                Toast.makeText(this, OfflineSavePolicy.afterLoginMessage(formOpen, false, pending.saveLabel()),
                        Toast.LENGTH_LONG).show();
            }
            finishLoginSync();
            return;
        }
        if (formOpen) {
            new AlertDialog.Builder(this).setTitle("登录成功")
                    .setMessage(OfflineSavePolicy.afterLoginDialog(pending.saveLabel()))
                    .setPositiveButton("知道了", null).show();
            if (BuildConfig.DEBUG) android.util.Log.i("OfflineState",
                    "post-login owner match: draft kept unsaved, not auto-queued");
        } else {
            Toast.makeText(this, OfflineSavePolicy.afterLoginMessage(false, true, pending.saveLabel()),
                    Toast.LENGTH_LONG).show();
        }
        finishLoginSync();
    }

    private void rememberSignIn(String identifier, String password) {
        try {
            NativeCredentialStore.save(this, identifier, password);
        } catch (Exception error) {
            android.util.Log.w("NativeCredentialStore", "Could not remember this sign-in", error);
            Toast.makeText(this, "账号密码未能加密保存，请稍后重试", Toast.LENGTH_SHORT).show();
        }
    }

    private static boolean hasSessionCookie(String cookies) {
        if (cookies == null) return false;
        for (String cookie : cookies.split(";"))
            if (cookie.trim().startsWith("schedule_session=")) return true;
        return false;
    }

    private static String formValue(String value) throws Exception {
        return URLEncoder.encode(value, StandardCharsets.UTF_8.name());
    }

    private JSONObject authForm(String path, String data) throws Exception {
        return authForm(path, data, NativePerformance.traceId());
    }

    private JSONObject authForm(String path, String data, String trace) throws Exception {
        long started = android.os.SystemClock.elapsedRealtime();
        int metricStatus = 0;
        HttpURLConnection connection = (HttpURLConnection) new URL(ORIGIN + path).openConnection();
        CookieManager cookies = CookieManager.getInstance();
        try {
            connection.setRequestProperty("Accept", "application/json");
            connection.setRequestProperty("X-Awesome-Client", "android");
            NativePerformance.attachTrace(connection, trace);
            String cookie = cookies.getCookie(ORIGIN);
            if (cookie != null) connection.setRequestProperty("Cookie", cookie);
            connection.setConnectTimeout(8000);
            connection.setReadTimeout(10000);
            connection.setInstanceFollowRedirects(false);
            if (data != null) {
                connection.setRequestMethod("POST");
                connection.setDoOutput(true);
                connection.setRequestProperty("Content-Type", "application/x-www-form-urlencoded; charset=UTF-8");
                try (OutputStream stream = connection.getOutputStream()) {stream.write(data.getBytes(StandardCharsets.UTF_8));}
            }
            int status = connection.getResponseCode();
            metricStatus = status;
            for (java.util.Map.Entry<String, java.util.List<String>> header : connection.getHeaderFields().entrySet())
                if ("Set-Cookie".equalsIgnoreCase(header.getKey()))
                    for (String value : header.getValue()) cookies.setCookie(ORIGIN, value);
            cookies.flush();
            if (status == 303 && path.endsWith("/logout")) return new JSONObject();
            JSONObject result = new JSONObject(readResponse(status < 400 ? connection.getInputStream() : connection.getErrorStream()));
            if (status >= 400) throw new IllegalStateException(result.optString("detail", "请求失败"));
            return result;
        } finally {
            connection.disconnect();
            String node = path.endsWith("/login") ? "login" : path.endsWith("/register") ? "register"
                    : path.endsWith("/logout") ? "logout" : "account";
            performance.record(node, "request", started, metricStatus, trace);
        }
    }

    private boolean showAcceptanceFixture(String screen) {
        if (screen != null && screen.startsWith("issues-")) return showIssues1316Fixture(screen);
        if (screen != null && screen.startsWith("event-workday-")) return showEventWorkdayFixture(screen);
        if (screen != null && (screen.startsWith("launcher-widget-") || "launcher-agenda".equals(screen))
                && BuildConfig.APPLICATION_ID.endsWith(".acceptance")) {
            try {
                var now = java.time.ZonedDateTime.now(CalendarProjection.DISPLAY_ZONE);
                JSONObject fixture = DemoCalendar.snapshot(now)
                        .put("user_id", "00000000-0000-0000-0000-000000000001")
                        .put("server_time", now.toOffsetDateTime().toString());
                OfflineStore.save(this, fixture);
                executor.execute(() -> LauncherEntries.publish(getApplicationContext()));
                initialHomePending = false;
                if ("launcher-agenda".equals(screen)) showNative(true);
                else AgendaWidget.showFixturePreview(this, screen);
                return true;
            } catch (Exception error) {
                android.util.Log.e("LauncherEntries", "Could not load the synthetic widget fixture", error);
                return false;
            }
        }
        if (BuildConfig.APPLICATION_ID.endsWith(".acceptance") && screen != null
                && screen.startsWith("schedule-nlp-") && hasSessionCookie(CookieManager.getInstance().getCookie(ORIGIN))) {
            String sample = switch (screen) {
                case "schedule-nlp-meeting" -> "明天下午三点到四点需要在天府三街十二楼会议室AB开会";
                case "schedule-nlp-all-day" -> "今天到明天外出培训";
                case "schedule-nlp-ambiguous" -> "七点到八点开会";
                default -> null;
            };
            if (sample != null) {
                initialHomePending = false;
                activeTab = CALENDAR_TAB;
                updateNavigation();
                showNative(false);
                syncSnapshot(true);
                openQuickRecord(sample, null);
                return true;
            }
        }
        if ("quick-record".equals(screen)) {
            quickRecord = new NativeQuickRecord(this, this::interpretText);
            quickRecord.show("明天下午三点和字节面试，地点望京，提前半小时提醒");
            return true;
        }
        if ("quick-record-missing".equals(screen)) {
            quickRecord = new NativeQuickRecord(this, this::interpretText);
            quickRecord.show("周五交作业");
            return true;
        }
        if ("account".equals(screen)) {
            try {
                currentSnapshot = new JSONObject("{\"user_id\":\"00000000-0000-0000-0000-000000000001\",\"profile\":{" +
                        "\"email\":\"demo@example.com\",\"display_name\":\"演示用户\"," +
                        "\"workday_start\":\"09:00\",\"workday_end\":\"18:00\"},\"outbox\":[]}");
                accountScreen.show(currentSnapshot, true);
                accountScreen.view().setVisibility(View.VISIBLE);
                navigation.setVisibility(View.VISIBLE);
                activeTab = ACCOUNT_TAB;
                updateNavigation();
                return true;
            } catch (Exception error) {
                return false;
            }
        }
        if ("account-stats".equals(screen)) {
            // Debug acceptance only: a synthetic session lets the real stats request run against
            // the loopback fixture. No real account, cookie or server is involved.
            try {
                currentSnapshot = new JSONObject("{\"user_id\":\"00000000-0000-0000-0000-000000000001\",\"profile\":{" +
                        "\"email\":\"demo@example.com\",\"display_name\":\"演示用户\"," +
                        "\"workday_start\":\"09:00\",\"workday_end\":\"18:00\"},\"outbox\":[]}");
                CookieManager.getInstance().setCookie(ORIGIN,
                        "schedule_session=synthetic-ui-refresh-session; Path=/; HttpOnly");
                CookieManager.getInstance().flush();
                accountScreen.show(currentSnapshot, true);
                accountScreen.view().setVisibility(View.VISIBLE);
                navigation.setVisibility(View.VISIBLE);
                activeTab = ACCOUNT_TAB;
                updateNavigation();
                return true;
            } catch (Exception error) {
                return false;
            }
        }
        if ("native-outbox".equals(screen)) {
            android.content.Context files = createDeviceProtectedStorageContext();
            try {
                String owner = "synthetic-acceptance";
                JSONObject state = NativeWorkspace.object("user_id", owner, "server_time", "2026-11-19T00:00:00Z");
                JSONObject command = NativeWorkspace.object("action", "create", "todo_id", "fixture-todo",
                        "title", "离线保存的合成待办", "due_date", LocalDate.now(CalendarProjection.DISPLAY_ZONE).toString());
                NativeOutbox.enqueue(state, "fixture-operation", "todos", command);
                OfflineStore.save(files, state);
                JSONObject restored = OfflineStore.load(files);
                JSONObject restoredOp = NativeOutbox.next(restored);
                if (restoredOp == null || !restoredOp.getJSONObject("command").toString().equals(command.toString()) ||
                        !restored.getJSONArray("todos").getJSONObject(0).optBoolean("awaiting_sync"))
                    throw new IllegalStateException("Expected optimistic todo and durable outbox");
                JSONObject accepted = new JSONObject(restored.toString());
                NativeOutbox.acknowledge(accepted, restoredOp, NativeWorkspace.object("todo",
                        NativeWorkspace.object("id", "fixture-todo", "title", command.getString("title"),
                                "due_date", command.getString("due_date"))));
                if (NativeOutbox.next(accepted) != null || accepted.getJSONArray("todos").length() != 1 ||
                        accepted.getJSONArray("todos").getJSONObject(0).optBoolean("awaiting_sync"))
                    throw new IllegalStateException("Expected one confirmed todo after acknowledgement");
                JSONObject original = NativeWorkspace.object("id", "fixture-event", "title", "旧标题",
                        "type", "personal", "start_at", "2026-12-14T09:00:00+08:00", "end_at", "2026-12-14T10:00:00+08:00",
                        "reminder_offsets_minutes", new JSONArray("[0,10,30,60,180,1440]"));
                JSONObject edit = NativeWorkspace.object("action", "edit", "event_id", "fixture-event",
                        "base_event", NativeOutbox.editBase(original), "event", NativeOutbox.editBase(original).put("title", "新标题"));
                accepted.put("confirmed_events", new JSONArray().put(original.put("note", "电脑上的新备注")));
                NativeOutbox.enqueue(accepted, "offline-edit", "events", edit);
                OfflineStore.save(files, accepted);
                JSONObject reloaded = OfflineStore.load(files);
                JSONObject pending = NativeOutbox.next(reloaded);
                JSONObject base = pending.getJSONObject("command").getJSONObject("base_event");
                if (!base.has("note") || !base.isNull("note") || !"旧标题".equals(base.getString("title"))
                        || !"[0,10,30,60,180,1440]".equals(base.getJSONArray("reminder_offsets_minutes").toString()))
                    throw new IllegalStateException("Edit baseline lost during offline reload");
                NativeOutbox.fail(reloaded, pending, 412, "日程修改冲突");
                if (NativeOutbox.next(reloaded) != null || pending.optInt("status") != 412
                        || !"电脑上的新备注".equals(reloaded.getJSONArray("events").getJSONObject(0).getString("note")))
                    throw new IllegalStateException("Stale edit must preserve confirmed data and stop retrying");
                android.util.Log.i("NativeOutboxContract", "PASS: optimistic write, Keystore reload and receipt, edit baseline and 412");
                initialHomePending = false;
                currentSnapshot = restored;
                dashboard.setSnapshot(restored);
                showNative(false);
                return true;
            } catch (Exception error) {
                android.util.Log.e("NativeOutboxContract", "FAIL: durable outbox contract", error);
                return false;
            } finally {
                try {OfflineStore.clear(files);}
                catch (RuntimeException error) {
                    android.util.Log.w("NativeOutboxContract", "Could not clear the fixture cache", error);
                }
            }
        }
        if ("calendar-now".equals(screen) || "calendar-deadline".equals(screen) || "calendar-repeat-layout".equals(screen)) {
            try {
                var now = java.time.ZonedDateTime.now(CalendarProjection.DISPLAY_ZONE);
                var midnight = now.toLocalDate().atStartOfDay(CalendarProjection.DISPLAY_ZONE);
                boolean repeatLayout = "calendar-repeat-layout".equals(screen);
                boolean deadline = "calendar-deadline".equals(screen) || repeatLayout;
                var start = now.minusHours(1).isBefore(midnight) ? midnight : now.minusHours(1);
                JSONObject event = new JSONObject().put("id", "fixture-in-progress")
                        .put("title", deadline ? "跨天维护窗口" : "正在进行的日程").put("type", "meeting")
                        .put("start_at", (deadline ? midnight.minusHours(4) : start).toOffsetDateTime().toString())
                        .put("end_at", (deadline ? now.plusHours(6).plusSeconds(20) : midnight.plusDays(1))
                                .toOffsetDateTime().toString());
                JSONArray events = new JSONArray().put(event);
                if (repeatLayout) {
                    event.put("title", "临期普通任务").put("priority", 20);
                    events.put(new JSONObject().put("id", "fixture-repeat")
                            .put("title", "每日重复任务").put("type", "personal").put("priority", 10)
                            .put("timezone", CalendarProjection.DISPLAY_ZONE.getId())
                            .put("repeat_weekdays", new JSONArray().put(now.getDayOfWeek().getValue() - 1))
                            .put("start_at", midnight.plusHours(8).toOffsetDateTime().toString())
                            .put("end_at", midnight.plusHours(22).toOffsetDateTime().toString()));
                }
                JSONObject fixture = new JSONObject().put("events", events);
                if (getPackageName().endsWith(".acceptance"))
                    fixture.put("user_id", "calendar-fixture").put("server_time", now.toInstant().toString());
                initialHomePending = false;
                activeTab = CALENDAR_TAB;
                updateNavigation();
                currentSnapshot = fixture;
                dashboard.setSnapshot(fixture);
                dashboard.selectDate(now.toLocalDate());
                showNative(true);
                return true;
            } catch (Exception error) {
                android.util.Log.e("CalendarLayout", "Could not show the active event", error);
                return false;
            }
        }
        if ("calendar-layout".equals(screen)) {
            try {
                JSONArray events = new JSONArray(readResponse(getAssets().open("android_calendar_layout.json")));
                JSONObject fixture = new JSONObject().put("events", events);
                initialHomePending = false;
                activeTab = CALENDAR_TAB;
                updateNavigation();
                currentSnapshot = fixture;
                dashboard.setSnapshot(fixture);
                dashboard.selectDate(LocalDate.parse("2026-11-29"));
                showNative(true);
                return true;
            } catch (Exception error) {
                android.util.Log.e("CalendarLayout", "Could not open calendar acceptance fixture", error);
                return false;
            }
        }
        if ("calendar-contract".equals(screen)) {
            try {
                JSONObject fixture = new JSONObject(readResponse(getAssets().open("calendar_projection_v1.json")));
                JSONArray input = fixture.getJSONArray("events");
                java.util.List<JSONObject> events = new java.util.ArrayList<>();
                for (int i = 0; i < input.length(); i++) events.add(input.getJSONObject(i));
                JSONObject days = fixture.getJSONObject("days");
                java.util.Iterator<String> keys = days.keys();
                while (keys.hasNext()) {
                    String key = keys.next();
                    JSONArray actual = new JSONArray();
                    for (CalendarProjection.Segment segment : CalendarProjection.forDay(events, LocalDate.parse(key),
                            java.time.LocalTime.parse(fixture.getString("workday_start")),
                            java.time.LocalTime.parse(fixture.getString("workday_end")))) {
                        actual.put(new JSONArray().put(segment.event.getString("id")).put(segment.startMinute)
                                .put(segment.endMinute).put(!segment.event.isNull("completed_at")));
                    }
                    if (!actual.toString().equals(days.getJSONArray(key).toString()))
                        throw new IllegalStateException("Calendar contract mismatch: " + key + " " + actual);
                }
                fixture.put("profile", new JSONObject().put("workday_start", fixture.getString("workday_start"))
                        .put("workday_end", fixture.getString("workday_end")));
                initialHomePending = false;
                activeTab = CALENDAR_TAB;
                updateNavigation();
                currentSnapshot = fixture;
                dashboard.setSnapshot(fixture);
                dashboard.selectDate(LocalDate.parse("2026-11-13"));
                showNative(true);
                android.util.Log.i("CalendarContract", "PASS: shared synthetic calendar fixture");
                return true;
            } catch (Exception error) {
                android.util.Log.e("CalendarContract", "FAIL: shared calendar fixture", error);
                return false;
            }
        }
        if ("native-experiences".equals(screen)) {
            try {
                currentSnapshot = new JSONObject("{\"experiences\":[{\"id\":\"demo\",\"title\":\"后端开发二面复盘\",\"company\":\"示例公司\",\"is_public\":true,\"questions\":[{},{}]},{\"id\":\"demo-private\",\"title\":\"我的下一场面试准备\",\"company\":\"示例团队\",\"is_public\":false,\"questions\":[]}]}");
                showExperienceList();
                return true;
            } catch (Exception ignored) { return false; }
        }
        if ("dashboard-navigation".equals(screen)) {
            try {
                var now = java.time.ZonedDateTime.now(CalendarProjection.DISPLAY_ZONE).withSecond(0).withNano(0);
                var day = now.toLocalDate().atStartOfDay(now.getZone());
                JSONArray sample = new JSONArray()
                        .put(acceptanceEvent("课程验收", now.plusMinutes(25), 55, false))
                        .put(acceptanceEvent("面试验收", now.plusMinutes(45), 60, false))
                        .put(acceptanceEvent("全天验收", day, 1440, true));
                currentSnapshot = new JSONObject().put("events", sample);
                dashboard.setSnapshot(currentSnapshot);
                initialHomePending = false;
                activeTab = CALENDAR_TAB;
                updateNavigation();
                showNative(true);
                return true;
            } catch (org.json.JSONException error) {
                return false;
            }
        }
        if ("dashboard-home".equals(screen) || "dashboard-calendar".equals(screen) ||
                "dashboard-next-day".equals(screen)) {
            initialHomePending = false;
            activeTab = CALENDAR_TAB;
            updateNavigation();
            try {
                LocalDate today = LocalDate.now(java.time.ZoneId.of("Asia/Shanghai"));
                String events = "{\"events\":[" +
                        "{\"id\":\"acceptance-overnight\",\"title\":\"跨天面试准备\"," +
                        "\"type\":\"personal\",\"start_at\":\"" + today + "T23:00:00+08:00\"," +
                        "\"end_at\":\"" + today.plusDays(1) + "T01:00:00+08:00\",\"completed_at\":null}," +
                        "{\"id\":\"acceptance-done\",\"title\":\"已完成的简历检查\"," +
                        "\"type\":\"personal\",\"start_at\":\"" + today + "T10:00:00+08:00\"," +
                        "\"end_at\":\"" + today + "T11:00:00+08:00\"," +
                        "\"completed_at\":\"" + today + "T11:15:00+08:00\"}]}";
                dashboard.setSnapshot(new JSONObject(events));
            } catch (Exception error) { return false; }
            showNative("dashboard-calendar".equals(screen));
            if ("dashboard-next-day".equals(screen)) {
                dashboard.showCalendar(true);
                dashboard.selectDate(LocalDate.now(java.time.ZoneId.of("Asia/Shanghai")).plusDays(1));
            }
            return true;
        }
        if ("series-detail".equals(screen) || "drag-calendar".equals(screen)) {
            initialHomePending = false;
            LocalDate day = LocalDate.now(CalendarProjection.DISPLAY_ZONE);
            try {
                JSONObject item = new JSONObject().put("id", "fixture").put("title", "练习编程")
                        .put("type", "personal").put("timezone", "Asia/Shanghai")
                        .put("start_at", day.minusDays(7) + "T01:30:00+08:00")
                        .put("end_at", day.minusDays(7) + "T10:30:00+08:00")
                        .put("workday_only", true).put("repeat_weekdays", new JSONArray("[0,1,2,3,4,5,6]"));
                currentSnapshot = new JSONObject().put("events", new JSONArray().put(item));
                if ("series-detail".equals(screen)) showEventFromSnapshot("fixture~" + day);
                else {
                    item.remove("repeat_weekdays");
                    item.put("start_at", day + "T10:00:00+08:00").put("end_at", day + "T16:00:00+08:00");
                    dashboard.setSnapshot(currentSnapshot);
                    showNative(true);
                }
            } catch (Exception error) { return false; }
            return true;
        }
        if ("event-detail".equals(screen)) {
            initialHomePending = false;
            activeTab = ADD_TAB;
            updateNavigation();
            try {
                eventScreen.showEvent(new JSONObject("{\"id\":\"acceptance-event\",\"title\":\"示例面试\"," +
                        "\"type\":\"interview\",\"start_at\":\"2026-10-12T10:00:00+08:00\"," +
                        "\"end_at\":\"2026-10-12T11:00:00+08:00\"}"));
            } catch (Exception error) { return false; }
            showEventScreen();
            return true;
        }
        if ("event".equals(screen) || "event-reminders".equals(screen)) {
            initialHomePending = false;
            activeTab = ADD_TAB;
            updateNavigation();
            eventScreen.showNew();
            showEventScreen();
            if ("event-reminders".equals(screen))
                eventScreen.post(eventScreen::openReminderChoices);
            return true;
        }
        if (!"export".equals(screen) && !"export-page2".equals(screen) &&
                !"export-options".equals(screen)) return false;
        try {
            File fixture = File.createTempFile("acceptance-export-", ".pdf", getCacheDir());
            try (InputStream input = getAssets().open("acceptance-export.pdf");
                 OutputStream output = new FileOutputStream(fixture)) { copy(input, output); }
            initialHomePending = false;
            activeTab = EXPERIENCES_TAB;
            updateNavigation();
            dashboard.setVisibility(View.GONE);
            eventScreen.setVisibility(View.GONE);
            exportScreen.setVisibility(View.VISIBLE);
            navigation.setVisibility(View.VISIBLE);
            exportScreen.open(fixture);
            if ("export-page2".equals(screen)) exportScreen.showPage(2);
            if ("export-options".equals(screen)) exportScreen.showOptions();
            return true;
        } catch (Exception error) {
            Toast.makeText(this, "验收示例无法打开", Toast.LENGTH_LONG).show();
            return false;
        }
    }

    /**
     * Debug-only editor states for the workday-only guard. The synthetic account works
     * 09:00–17:00; no fixture reads or writes account, invitation, or network data.
     */
    private boolean showEventWorkdayFixture(String screen) {
        try {
            var now = java.time.ZonedDateTime.now(CalendarProjection.DISPLAY_ZONE).withSecond(0).withNano(0);
            var day = now.toLocalDate().plusDays(1);
            JSONObject profile = new JSONObject().put("workday_start", "09:00").put("workday_end", "17:00");
            JSONObject snapshot = new JSONObject().put("user_id", "synthetic-workday")
                    .put("profile", profile).put("events", new JSONArray()).put("outbox", new JSONArray());
            currentSnapshot = snapshot;
            dashboard.setSnapshot(snapshot);
            initialHomePending = false;
            activeTab = ADD_TAB;
            updateNavigation();
            switch (screen) {
                case "event-workday-new" -> eventScreen.showNewAt(now.toLocalDate(), 10 * 60);
                case "event-workday-interpreted", "event-workday-inside" -> {
                    boolean inside = "event-workday-inside".equals(screen);
                    JSONObject draft = new JSONObject()
                            .put("title", inside ? "工作时段边界日程" : "清晨整理材料")
                            .put("type", "personal").put("event_type", "personal")
                            .put("start_at", day.atTime(inside ? 9 : 7, 0).atZone(CalendarProjection.DISPLAY_ZONE).toOffsetDateTime().toString())
                            .put("end_at", day.atTime(inside ? 17 : 8, 0).atZone(CalendarProjection.DISPLAY_ZONE).toOffsetDateTime().toString())
                            .put("all_day", false).put("date_only", false).put("workday_only", true)
                            .put("timezone", CalendarProjection.DISPLAY_ZONE.getId())
                            .put("source_text", inside ? "明天九点到五点处理材料" : "明天早上七点整理材料")
                            .put("missing_fields", new JSONArray()).put("assumptions", new JSONArray());
                    JSONObject meta = new JSONObject(draft.toString())
                            .put("engine", "fixture").put("capture_node", "event_interpret");
                    eventScreen.showInterpreted(draft, "快速记录", meta);
                }
                case "event-workday-parsed" -> {
                    JSONObject parsed = new JSONObject()
                            .put("title", "清晨面试邀请").put("type", "interview")
                            .put("start_at", day.atTime(7, 0).atZone(CalendarProjection.DISPLAY_ZONE).toOffsetDateTime().toString())
                            .put("end_at", day.atTime(8, 0).atZone(CalendarProjection.DISPLAY_ZONE).toOffsetDateTime().toString())
                            .put("all_day", false).put("workday_only", true)
                            .put("timezone", CalendarProjection.DISPLAY_ZONE.getId()).put("skip_weekends", true);
                    eventScreen.applyParsed(parsed, "合成邀请：明天早上七点面试");
                }
                case "event-workday-existing" -> {
                    JSONObject event = new JSONObject()
                            .put("id", "fixture-workday-existing").put("title", "清晨既有日程")
                            .put("type", "personal")
                            .put("start_at", day.atTime(7, 0).atZone(CalendarProjection.DISPLAY_ZONE).toOffsetDateTime().toString())
                            .put("end_at", day.atTime(8, 0).atZone(CalendarProjection.DISPLAY_ZONE).toOffsetDateTime().toString())
                            .put("all_day", false).put("workday_only", true)
                            .put("timezone", CalendarProjection.DISPLAY_ZONE.getId())
                            .put("reminder_offsets_minutes", new JSONArray());
                    eventScreen.showEvent(event);
                }
                default -> { return false; }
            }
            showEventScreen();
            return true;
        } catch (Exception error) {
            android.util.Log.e("WorkdayFixture", "Could not open the synthetic workday fixture", error);
            return false;
        }
    }

    /**
     * Debug-only fixtures for GitHub #13–#16. Every account, event, card, key and PCM buffer here is
     * synthetic; the fixtures only drive the real routing, store, sync and note paths for acceptance.
     */
    private boolean showIssues1316Fixture(String screen) {
        try {
            switch (screen) {
                case "issues-seed-session": return issuesSeedSession();
                case "issues-voice-reset": return issuesVoiceFixture(false);
                case "issues-voice-capture": return issuesVoiceFixture(true);
                case "issues-voice-cancel": return issuesRunSyntheticCapture(true);
                case "issues-session-expire": return issuesSessionExpireFixture();
                case "issues-quick-record":
                case "issues-voice-quick-record":
                case "issues-voice-quick-record-manual":
                    return issuesQuickRecordFixture(screen);
                case "issues-new-event": return issuesNewEventFixture();
                case "issues-bagu-pending": return issuesBaguFixture(1);
                case "issues-bagu-overflow": return issuesBaguFixture(51);
                case "issues-sync-no-snapshot": return issuesNoSnapshotFixture();
                default: return false;
            }
        } catch (Exception error) {
            android.util.Log.e("IssuesFixture", "Could not open synthetic fixture " + screen, error);
            return false;
        }
    }

    /** Seeds the synthetic account A session cookie, cached snapshot and clean sync state. */
    private boolean issuesSeedSession() throws Exception {
        JSONObject snapshot = issuesSnapshot(ACCEPTANCE_OWNER, "fixture@example.com", "合成用户A");
        CookieManager.getInstance().setCookie(ORIGIN,
                "schedule_session=" + ACCEPTANCE_SESSION + "; Path=/; HttpOnly");
        CookieManager.getInstance().flush();
        String cookie = CookieManager.getInstance().getCookie(ORIGIN);
        OfflineStore.save(this, snapshot);
        NativeBaguStore.clearAll(this, ACCEPTANCE_OWNER);
        OfflineStore.setSyncFlag(this, SyncStatus.calendarConfirmedKey(ACCEPTANCE_OWNER), false);
        OfflineStore.setSyncFlag(this, SyncStatus.baguConfirmedKey(ACCEPTANCE_OWNER), false);
        OfflineStore.setSyncFlag(this, SyncStatus.baguFailedKey(ACCEPTANCE_OWNER), false);
        getSharedPreferences("glm-options", MODE_PRIVATE).edit().putBoolean("parser-cloud", false).apply();
        currentSnapshot = snapshot;
        sessionOwner = ACCEPTANCE_OWNER;
        sessionCookie = cookie;
        sessionCsrf = ACCEPTANCE_CSRF;
        initialHomePending = false;
        activeTab = CALENDAR_TAB;
        updateNavigation();
        dashboard.setSnapshot(snapshot);
        showNative(true);
        android.util.Log.i("IssuesFixture", "seeded synthetic session A, cookiePresent="
                + hasSessionCookie(cookie) + " owner=" + ACCEPTANCE_OWNER);
        return true;
    }

    private JSONObject issuesCachedSnapshot() {
        JSONObject snapshot = currentSnapshot;
        if (snapshot != null) return snapshot;
        try { return OfflineStore.load(this); }
        catch (Exception ignored) { return null; }
    }

    private JSONObject issuesSnapshot(String owner, String email, String name) throws Exception {
        var now = java.time.ZonedDateTime.now(CalendarProjection.DISPLAY_ZONE).withSecond(0).withNano(0);
        var day = now.toLocalDate().plusDays(1);
        JSONObject profile = new JSONObject().put("user_id", owner).put("email", email)
                .put("display_name", name).put("workday_start", "09:00").put("workday_end", "18:00");
        JSONObject event = new JSONObject().put("id", "synthetic-issues-seed")
                .put("title", "合成种子日程").put("type", "personal")
                .put("start_at", day.atTime(10, 0).atZone(CalendarProjection.DISPLAY_ZONE).toOffsetDateTime().toString())
                .put("end_at", day.atTime(11, 0).atZone(CalendarProjection.DISPLAY_ZONE).toOffsetDateTime().toString())
                .put("timezone", CalendarProjection.DISPLAY_ZONE.getId()).put("all_day", false)
                .put("workday_only", false).put("skip_weekends", false)
                .put("repeat_weekdays", new JSONArray()).put("reminder_offsets_minutes", new JSONArray())
                .put("reference_links", new JSONArray()).put("note", JSONObject.NULL)
                .put("location_text", JSONObject.NULL).put("completed_at", JSONObject.NULL)
                .put("cancelled_at", JSONObject.NULL).put("created_at", now.toOffsetDateTime().toString())
                .put("updated_at", now.toOffsetDateTime().toString());
        return new JSONObject().put("schema_version", 1).put("user_id", owner)
                .put("server_time", now.toOffsetDateTime().toString())
                .put("calendar_server_time", now.toOffsetDateTime().toString())
                .put("profile", profile).put("events", new JSONArray().put(event))
                .put("todos", new JSONArray()).put("ideas", new JSONArray())
                .put("experiences", new JSONArray()).put("outbox", new JSONArray());
    }

    /** Installs a synthetic personal key and enables direct ASR/cloud toggles for the cached owner. */
    private boolean issuesPrepareVoice(boolean resetCooldown) throws Exception {
        JSONObject snapshot = issuesCachedSnapshot();
        if (snapshot == null) return false;
        String owner = snapshot.optString("user_id", "");
        if (owner.isEmpty()) return false;
        if (resetCooldown || !OfflineStore.hasPersonalGlmKey(this, owner))
            OfflineStore.savePersonalGlmKey(this, owner, ACCEPTANCE_KEY);
        getSharedPreferences("glm-options", MODE_PRIVATE).edit()
                .putBoolean(owner, true).putBoolean("asr-cloud", true)
                .putBoolean("parser-cloud", false).apply();
        if (resetCooldown) NativeGlmSettings.clearPersonalAsrCooldown(this, owner);
        return true;
    }

    private boolean issuesVoiceFixture(boolean capture) throws Exception {
        if (!issuesPrepareVoice(!capture)) return false;
        if (capture) return issuesRunSyntheticCapture(false);
        JSONObject snapshot = issuesCachedSnapshot();
        String owner = snapshot == null ? "" : snapshot.optString("user_id", "");
        currentSnapshot = snapshot;
        initialHomePending = false;
        activeTab = CALENDAR_TAB;
        updateNavigation();
        if (snapshot != null) dashboard.setSnapshot(snapshot);
        showNative(true);
        android.util.Log.i("VoiceCooldownFixture", "voice reset owner=" + owner
                + " keyPresent=" + OfflineStore.hasPersonalGlmKey(this, owner)
                + " cooldown=" + NativeGlmSettings.personalAsrCooling(this, owner));
        return true;
    }

    /** Feeds one synthetic 1 second PCM buffer through the real post-capture routing path. */
    private boolean issuesRunSyntheticCapture(boolean cancel) throws Exception {
        String cookie = CookieManager.getInstance().getCookie(ORIGIN);
        JSONObject snapshot = issuesCachedSnapshot();
        if (snapshot == null || !hasSessionCookie(cookie)) {
            android.util.Log.e("VoiceCooldownFixture", "capture needs the synthetic session cookie and cached snapshot");
            return false;
        }
        String owner = snapshot.optString("user_id", "");
        currentSnapshot = snapshot;
        sessionOwner = owner;
        sessionCookie = cookie;
        sessionCsrf = ACCEPTANCE_CSRF;
        if (!issuesPrepareVoice(false)) return false;
        initialHomePending = false;
        activeTab = CALENDAR_TAB;
        updateNavigation();
        dashboard.setSnapshot(snapshot);
        showNative(false);
        NativeQuickRecord target = openQuickRecord("", null);
        String trace = NativePerformance.traceId();
        target.beginTranscription(trace, this::cancelVoiceInput);
        byte[] pcm = issuesPcm(1.0);
        VoicePlan plan = voicePlan(owner, true);
        java.util.function.BooleanSupplier cancelled;
        if (cancel) {
            AtomicBoolean flag = new AtomicBoolean(false);
            syncHandler.postDelayed(() -> flag.set(true), 250);
            cancelled = flag::get;
        } else {
            cancelled = () -> false;
        }
        long now = SystemClock.elapsedRealtime();
        android.util.Log.i("VoiceCooldownFixture", "capture mode=" + (cancel ? "cancel" : "normal")
                + " pcmBytes=" + pcm.length + " route=" + plan.route()
                + " cooldownBefore=" + NativeGlmSettings.personalAsrCooling(this, owner));
        handleCapturedPcm(pcm, null, target, cookie, trace, now, now, plan.glmOwner(), plan.forceLocal(), cancelled);
        return true;
    }

    private static byte[] issuesPcm(double seconds) {
        int samples = (int) (PcmRecorder.RATE * seconds);
        byte[] pcm = new byte[samples * 2];
        for (int i = 0; i < samples; i++) {
            short value = (short) (Math.sin(2 * Math.PI * 440 * i / PcmRecorder.RATE) * 6000);
            pcm[2 * i] = (byte) (value & 0xff);
            pcm[2 * i + 1] = (byte) ((value >> 8) & 0xff);
        }
        return pcm;
    }

    private boolean issuesSessionExpireFixture() throws Exception {
        JSONObject snapshot = issuesSnapshot(ACCEPTANCE_OWNER, "fixture@example.com", "合成用户A");
        OfflineStore.save(this, snapshot);
        currentSnapshot = snapshot;
        dashboard.setSnapshot(snapshot);
        sessionCsrf = null;
        sessionCookie = null;
        sessionOwner = null;
        initialHomePending = false;
        android.util.Log.i("OfflineState", "fixture: expiring the synthetic session with cached data present");
        expireSession();
        return true;
    }

    private boolean issuesQuickRecordFixture(String screen) {
        JSONObject snapshot = issuesCachedSnapshot();
        if (snapshot == null) return false;
        String cookie = CookieManager.getInstance().getCookie(ORIGIN);
        boolean signedIn = hasSessionCookie(cookie);
        currentSnapshot = snapshot;
        sessionOwner = signedIn ? snapshot.optString("user_id", "") : null;
        sessionCookie = signedIn ? cookie : null;
        sessionCsrf = signedIn ? ACCEPTANCE_CSRF : null;
        initialHomePending = false;
        activeTab = CALENDAR_TAB;
        updateNavigation();
        dashboard.setSnapshot(snapshot);
        if (signedIn) {
            showNative(false);
        } else {
            dashboard.setReadOnly(true, () -> showNativeAuth("login"));
            showNative(true);
        }
        NativeQuickRecord target = openQuickRecord("明天上午十点合成保存验证", null);
        if ("issues-voice-quick-record".equals(screen))
            target.acceptanceTranscript("明天上午九点讨论苹果", "明天上午九点讨论香蕉");
        else if ("issues-voice-quick-record-manual".equals(screen))
            target.acceptanceTranscript("明天上午九点讨论苹果", "校对内容");
        return true;
    }

    private boolean issuesNewEventFixture() {
        JSONObject snapshot = issuesCachedSnapshot();
        if (snapshot == null) return false;
        String cookie = CookieManager.getInstance().getCookie(ORIGIN);
        boolean signedIn = hasSessionCookie(cookie);
        currentSnapshot = snapshot;
        sessionOwner = signedIn ? snapshot.optString("user_id", "") : null;
        sessionCookie = signedIn ? cookie : null;
        initialHomePending = false;
        activeTab = ADD_TAB;
        updateNavigation();
        dashboard.setSnapshot(snapshot);
        eventScreen.showNew();
        showEventScreen();
        return true;
    }

    private boolean issuesBaguFixture(int count) throws Exception {
        JSONObject snapshot = issuesCachedSnapshot();
        if (snapshot == null) return false;
        String owner = snapshot.optString("user_id", "");
        if (owner.isEmpty()) return false;
        NativeBaguStore.clearAll(this, owner);
        OfflineStore.setSyncFlag(this, SyncStatus.baguFailedKey(owner), false);
        OfflineStore.setSyncFlag(this, SyncStatus.baguConfirmedKey(owner), false);
        for (int i = 1; i <= count; i++) {
            JSONObject card = new JSONObject().put("card_id", "synthetic-issues-bagu-" + i)
                    .put("question", "合成收藏题 " + i + "：用于验收待同步队列").put("marked", true)
                    .put("category", "fundamentals").put("technology", "mysql")
                    .put("topic", "index").put("difficulty", "medium");
            NativeBaguStore.setFavorite(this, owner, card, true);
        }
        currentSnapshot = snapshot;
        sessionOwner = hasSessionCookie(CookieManager.getInstance().getCookie(ORIGIN)) ? owner : null;
        dashboard.setSnapshot(snapshot);
        initialHomePending = false;
        showAccountScreen();
        android.util.Log.i("IssuesFixture", "seeded " + count + " synthetic favorite intents");
        return true;
    }

    private boolean issuesNoSnapshotFixture() {
        acceptanceHoldSync = true;
        stopBackgroundSync();
        currentSnapshot = null;
        initialHomePending = false;
        showAccountScreen();
        android.util.Log.i("IssuesFixture", "sync panel fixture: snapshot=null loggedIn="
                + hasSessionCookie(CookieManager.getInstance().getCookie(ORIGIN)));
        return true;
    }

    private int dp(float value) {
        return (int) (value * getResources().getDisplayMetrics().density + .5f);
    }

    private RippleDrawable tabBackground(boolean active) {
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(active ? Color.rgb(221, 245, 243) : Color.TRANSPARENT);
        shape.setCornerRadius(dp(12));
        return new RippleDrawable(ColorStateList.valueOf(0x28007A7F), shape, null);
    }

    private JSONObject acceptanceEvent(String title, java.time.ZonedDateTime start, int minutes, boolean allDay)
            throws org.json.JSONException {
        return new JSONObject().put("id", "fixture-" + minutes).put("title", title).put("type", "course")
                .put("start_at", start.toOffsetDateTime().toString())
                .put("end_at", start.plusMinutes(minutes).toOffsetDateTime().toString())
                .put("all_day", allDay);
    }

    private void updateNavigation() {
        for (int i = 0; i < tabs.length; i++) {
            TextView tab = tabs[i];
            if (tab == null) continue;
            boolean active = i == activeTab;
            tab.setBackground(tabBackground(active));
            int color = active ? Color.rgb(0, 122, 127) : Color.rgb(92, 108, 122);
            tab.setTextColor(color);
            tab.setCompoundDrawableTintList(ColorStateList.valueOf(color));
            tab.setTypeface(null, active ? Typeface.BOLD : Typeface.NORMAL);
            tab.setContentDescription(tab.getText().toString() +
                    (active ? "，当前页面" : "") +
                    (i == ACCOUNT_TAB && appUpdate != null && appUpdate.available() ? "，有新版本" : ""));
        }
        updateVoiceFab();
    }

    /** The floating voice entry belongs to the experience and account tabs only. */
    private void updateVoiceFab() {
        if (voiceFab == null || authScreen == null) return;
        boolean account = accountScreen != null && accountScreen.view().getVisibility() == View.VISIBLE;
        boolean experiences = experienceHub.getVisibility() == View.VISIBLE
                || experienceList.getVisibility() == View.VISIBLE;
        boolean elsewhere = dashboard.getVisibility() == View.VISIBLE
                || eventScreen.getVisibility() == View.VISIBLE
                || exportScreen.getVisibility() == View.VISIBLE
                || offlineVisible || authScreen.showing() || experienceHub.showsBagu();
        voiceFab.setVisibility((account || experiences) && !elsewhere ? View.VISIBLE : View.GONE);
    }

    /** Keeps the status bar strip the same tone as the page that owns it. */
    private void tintStatusBar(int color) {
        if (getWindow() == null) return;
        getWindow().setStatusBarColor(color);
    }

    private void renderAppUpdate() {
        accountScreen.renderUpdate(appUpdate);
        int badgeVisibility = appUpdate.available() ? View.VISIBLE : View.GONE;
        if (myUpdateBadge.getVisibility() != badgeVisibility) {
            myUpdateBadge.setVisibility(badgeVisibility);
            updateNavigation();
        }
    }

    private void selectTab(int index) {
        if (isDestroyed()) return;
        hideGlmNotice();
        clearPendingSave();
        if (authScreen.showing()) authScreen.close();
        if (exportScreen.getVisibility() == View.VISIBLE) leaveExport();
        boolean returningToCalendar = index == CALENDAR_TAB && activeTab == CALENDAR_TAB
                && dashboard.getVisibility() == View.VISIBLE;
        activeTab = index;
        updateNavigation();
        if (index == CALENDAR_TAB) {
            showNative(true);
            // The removed top bar used to jump back to today; the calendar tab keeps that shortcut.
            if (returningToCalendar) dashboard.showToday();
            syncSnapshot(false);
            return;
        }
        if (index == ADD_TAB) {
            failedEventOperation = null;
            eventScreen.showNew();
            showEventScreen();
            return;
        }
        if (index == EXPERIENCES_TAB) {
            showExperienceHub();
            return;
        }
        showAccountScreen();
    }
    private void setCalendarBars(boolean visible) {
        navigation.setVisibility(visible ? View.VISIBLE : View.GONE);
        voiceEntry.setVisibility(visible ? View.VISIBLE : View.GONE);
    }

    @Override public void onConfigurationChanged(android.content.res.Configuration config) {
        super.onConfigurationChanged(config);
        dashboard.refreshLayout(config.orientation);
        if (dashboard.getVisibility() == View.VISIBLE)
            setCalendarBars(!dashboard.showingCalendar() ||
                    config.orientation != android.content.res.Configuration.ORIENTATION_LANDSCAPE);
    }

    private void showNative(boolean calendar) {
        hideGlmNotice();
        clearPendingSave();
        long started = android.os.SystemClock.elapsedRealtime();
        hideExperienceHub();
        if (experienceList != null) experienceList.setVisibility(View.GONE);
        offlineVisible = false;
        offline.setVisibility(View.GONE);
        retry.setVisibility(View.GONE);
        eventScreen.setVisibility(View.GONE);
        exportScreen.setVisibility(View.GONE);
        if (accountScreen != null) accountScreen.view().setVisibility(View.GONE);
        boolean session = hasSessionCookie(CookieManager.getInstance().getCookie(ORIGIN));
        dashboard.setVisibility(View.VISIBLE);
        if (currentSnapshot == null && !session) {
            dashboard.setReadOnly(false, () -> showNativeAuth("login"));
            if (!dashboard.showingDemo())
                dashboard.setDemo(DemoCalendar.snapshot(java.time.ZonedDateTime.now(CalendarProjection.DISPLAY_ZONE)),
                        () -> showNativeAuth("login"));
        } else if (dashboard.showingDemo()) {
            dashboard.setSnapshot(currentSnapshot);
        }
        if (session || currentSnapshot == null) dashboard.setReadOnly(false, () -> showNativeAuth("login"));
        dashboard.showCalendar(calendar);
        if (currentSnapshot != null) dashboard.post(() ->
                performance.record(calendar ? "calendar" : "home", "cache_render", started, 200));
        setCalendarBars(!calendar || getResources().getConfiguration().orientation
                != android.content.res.Configuration.ORIENTATION_LANDSCAPE);
        tintStatusBar(Color.WHITE);
        updateVoiceFab();
    }

    private void showEventScreen() {
        hideGlmNotice();
        clearPendingSave();
        hideExperienceHub();
        if (experienceList != null) experienceList.setVisibility(View.GONE);
        offlineVisible = false;
        offline.setVisibility(View.GONE);
        retry.setVisibility(View.GONE);
        dashboard.setVisibility(View.GONE);
        eventScreen.setVisibility(View.VISIBLE);
        exportScreen.setVisibility(View.GONE);
        if (accountScreen != null) accountScreen.view().setVisibility(View.GONE);
        navigation.setVisibility(View.VISIBLE);
        cancelVoiceInput();
        voiceEntry.setVisibility(View.GONE);
        addVoiceButton.setVisibility(eventScreen.editingEventId() == null ? View.VISIBLE : View.GONE);
        tintStatusBar(Color.WHITE);
        updateVoiceFab();
    }

    private void showEventFromSnapshot(String id) {
        showEventFromSnapshot(id, false);
    }

    private void showEventFromSnapshot(String id, boolean editSeries) {
        failedEventOperation = null;
        String[] occurrence = id.split("~", 2);
        JSONArray events = currentSnapshot == null ? null : currentSnapshot.optJSONArray("events");
        if (events != null) for (int i = 0; i < events.length(); i++) {
            JSONObject event = events.optJSONObject(i);
            if (event != null && occurrence[0].equals(event.optString("id"))) {
                if (occurrence.length == 2) {
                    try {event = CalendarProjection.occurrence(event, LocalDate.parse(occurrence[1]));}
                    catch (Exception error) {event = null;}
                    if (event == null) break;
                }
                eventScreen.showEvent(event, editSeries);
                showEventScreen();
                return;
            }
        }
        Toast.makeText(this, "日程正在同步，请稍后重试", Toast.LENGTH_SHORT).show();
        syncSnapshot(true);
    }

    private void confirmDeleteEvent(String id) {
        JSONObject saved = findEvent(currentSnapshot, id);
        boolean repeating = saved != null && CalendarProjection.isRepeating(saved);
        new AlertDialog.Builder(this).setTitle(repeating ? "删除重复系列？" : "删除日程？")
                .setMessage(repeating ? "删除后无法恢复；已完成的重复记录会保留" : "删除后无法恢复")
                .setNegativeButton("取消", null)
                .setPositiveButton("删除", (dialog, which) -> writeEventRequest("DELETE", id, null))
                .show();
    }

    /** Move a dragged timeline card: keep every other field and only change the bounds. */
    private void rescheduleEvent(String id, java.time.ZonedDateTime start, java.time.ZonedDateTime end) {
        JSONObject snapshot = currentSnapshot;
        JSONObject saved = findEvent(snapshot, id);
        if (saved == null) {
            Toast.makeText(this, "日程正在同步，请稍后重试", Toast.LENGTH_SHORT).show();
            syncSnapshot(true);
            return;
        }
        try {
            // A recurring instance supplies wall times, never a new series start date.
            if (id.contains("~")) {
                LocalDate anchor = OffsetDateTime.parse(saved.getString("start_at"))
                        .atZoneSameInstant(start.getZone()).toLocalDate();
                start = anchor.atTime(start.toLocalTime()).atZone(start.getZone());
                end = anchor.atTime(end.toLocalTime()).atZone(end.getZone());
            }
            JSONObject payload = NativeOutbox.editBase(saved);
            payload.put("event_type", payload.remove("type"));
            payload.put("start_at", start.format(java.time.format.DateTimeFormatter.ISO_OFFSET_DATE_TIME));
            payload.put("end_at", end.format(java.time.format.DateTimeFormatter.ISO_OFFSET_DATE_TIME));
            writeEventRequest("PUT", id, payload, saved);
        } catch (Exception error) {
            Toast.makeText(this, "无法调整日程时间", Toast.LENGTH_SHORT).show();
        }
    }

    /** Priority-only command; the server keeps the rest of the event untouched. */
    private void setEventPriority(String id, int priority) {
        JSONObject snapshot = currentSnapshot;
        if (snapshot == null) return;
        try {
            JSONObject command = NativeWorkspace.object("action", "priority",
                    "event_id", id.split("~", 2)[0], "priority", priority, "priority_scale", 20);
            sendCalendarCommand(snapshot.optString("user_id"), java.util.UUID.randomUUID().toString(),
                    command, null, null);
        } catch (Exception error) {
            Toast.makeText(this, "无法调整优先级", Toast.LENGTH_SHORT).show();
        }
    }

    private JSONObject findEvent(JSONObject snapshot, String id) {
        JSONArray events = snapshot == null ? null : snapshot.optJSONArray("events");
        if (events == null) return null;
        String base = id.split("~", 2)[0];
        for (int i = 0; i < events.length(); i++) {
            JSONObject event = events.optJSONObject(i);
            if (event != null && base.equals(event.optString("id"))) return event;
        }
        return null;
    }

    private void parseInvitation(String rawText) {
        String cookie = CookieManager.getInstance().getCookie(ORIGIN);
        if (cookie == null || cookie.isEmpty()) {
            Toast.makeText(this, "请先登录", Toast.LENGTH_SHORT).show();
            return;
        }
        executor.execute(() -> {
            HttpURLConnection connection = null;
            try {
                String csrf = currentCsrf(cookie);
                if (csrf == null) throw new IllegalStateException("登录已过期");
                connection = (HttpURLConnection) new URL(ORIGIN + "/api/mobile/v1/events/parse").openConnection();
                connection.setRequestMethod("POST");
                connection.setRequestProperty("Cookie", cookie);
                connection.setRequestProperty("X-CSRF-Token", csrf);
                connection.setRequestProperty("Content-Type", "application/json; charset=UTF-8");
                connection.setRequestProperty("X-Awesome-Client", "android");
                connection.setConnectTimeout(8000);
                connection.setReadTimeout(10000);
                connection.setDoOutput(true);
                try (OutputStream output = connection.getOutputStream()) {
                    output.write(new JSONObject().put("raw_text", rawText).toString()
                            .getBytes(StandardCharsets.UTF_8));
                }
                if (connection.getResponseCode() != 200)
                    throw new IllegalStateException("邀请解析失败，请检查内容或手动填写");
                JSONObject parsed = new JSONObject(readResponse(connection.getInputStream()));
                runOnUiThread(() -> {
                    eventScreen.applyParsed(parsed, rawText);
                    Toast.makeText(this, "已填入解析结果，请核对后保存", Toast.LENGTH_LONG).show();
                });
            } catch (Exception error) {
                runOnUiThread(() -> Toast.makeText(this, error.getMessage(), Toast.LENGTH_LONG).show());
            } finally {
                if (connection != null) connection.disconnect();
            }
        });
    }

    private void showQuickRecord() {
        openQuickRecord("", null);
    }

    private NativeQuickRecord openQuickRecord(String text, String notice) {
        if (quickRecord != null) quickRecord.dismissNow();
        quickRecord = new NativeQuickRecord(this, this::interpretText, false);
        quickRecord.setManualEntry(note -> {
            activeTab = ADD_TAB;
            updateNavigation();
            eventScreen.showNew(note);
            showEventScreen();
        });
        quickRecord.show(text, notice);
        return quickRecord;
    }

    private void recordCaptureResult(String node, String metric, long started, int status, String cookie, String trace) {
        if (!hasSessionCookie(cookie) || !cookie.equals(CookieManager.getInstance().getCookie(ORIGIN))) return;
        performance.record(node, metric, started, status, trace);
        performance.flush(cookie, sessionCsrf);
    }

    private boolean startVoiceCapture(float y) {
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, VOICE_MIC_REQUEST);
            Toast.makeText(this, "请允许麦克风权限后再按住说话", Toast.LENGTH_SHORT).show();
            return false;
        }
        try {
            cancelVoiceInput();
            voiceTrace = NativePerformance.traceId();
            voiceStarted = SystemClock.elapsedRealtime();
            voiceSession = PcmRecorder.start();
        } catch (RuntimeException error) {
            cancelVoiceInput();
            Toast.makeText(this, "无法开始录音，请检查麦克风", Toast.LENGTH_SHORT).show();
            return false;
        }
        navigation.setVisibility(View.GONE);
        if (voiceFab != null) voiceFab.setVisibility(View.GONE);
        boolean signedIn = hasSessionCookie(CookieManager.getInstance().getCookie(ORIGIN));
        String owner = signedIn ? sessionOwner : null;
        VoicePlan plan = voicePlan(owner, signedIn);
        voiceForceLocal = plan.forceLocal();
        voiceGlmOwner = plan.glmOwner();
        voiceCapture.begin(y, switch (plan.route()) {
            case CLOUD_DISABLED -> "云端语音已关闭，使用本机 Zipformer 转写";
            case COOLING -> "个人直连失败后冷却中，先用本机 Zipformer 转写";
            case PERSONAL -> "松手后在手机上直连智谱，失败时使用本机转写";
            case BAIDU -> "松手后经应用服务器发送至百度云转写，失败时使用本机转写";
            case LOCAL_SIGNED_OUT -> "本机转写";
        });
        syncHandler.post(voiceLevelTick);
        return true;
    }

    private record VoicePlan(PersonalAsrPolicy.Route route, boolean forceLocal, String glmOwner) { }

    /** One routing plan shared by real voice capture and the debug acceptance fixture. */
    private VoicePlan voicePlan(String owner, boolean signedIn) {
        boolean cloudAsr = NativeGlmSettings.usesCloudAsr(this);
        boolean personal = cloudAsr && signedIn && NativeGlmSettings.usesPersonalAsr(this, owner);
        boolean cooling = personal && NativeGlmSettings.personalAsrCooling(this, owner);
        PersonalAsrPolicy.Route route = PersonalAsrPolicy.route(cloudAsr, personal, cooling, signedIn);
        boolean forceLocal = route == PersonalAsrPolicy.Route.CLOUD_DISABLED
                || route == PersonalAsrPolicy.Route.COOLING
                || route == PersonalAsrPolicy.Route.LOCAL_SIGNED_OUT;
        String glmOwner = route == PersonalAsrPolicy.Route.PERSONAL ? owner : null;
        if (BuildConfig.DEBUG) android.util.Log.i("VoiceCooldown",
                "route=" + route + " signedIn=" + signedIn + " cooling=" + cooling + " personal=" + personal);
        return new VoicePlan(route, forceLocal, glmOwner);
    }

    private void releaseVoiceCapture() {
        syncHandler.removeCallbacks(voiceLevelTick);
        voiceCapture.finish();
    }

    private void finishVoiceInput() {
        PcmRecorder session = voiceSession;
        if (session == null) return;
        long releasedAt = SystemClock.elapsedRealtime();
        long recordedAt = voiceStarted;
        String trace = voiceTrace;
        String glmOwner = voiceGlmOwner;
        boolean forceLocal = voiceForceLocal;
        String cookie = CookieManager.getInstance().getCookie(ORIGIN);
        NativeQuickRecord target = openQuickRecord("", null);
        target.beginTranscription(trace, () -> {
            if (voiceSession == session) cancelVoiceInput();
        });
        session.stop();
        session.finished.whenComplete((pcm, error) -> runOnUiThread(() -> {
            if (voiceSession != session || !captureIsCurrent(target, cookie)) return;
            java.util.function.BooleanSupplier cancelled = () -> voiceSession != session ||
                    !java.util.Objects.equals(cookie, CookieManager.getInstance().getCookie(ORIGIN));
            handleCapturedPcm(pcm, error, target, cookie, trace, releasedAt, recordedAt, glmOwner, forceLocal, cancelled);
        }));
    }

    /**
     * Runs after PCM exists. Kept as one path for real capture and the debug fixture so routing,
     * classified direct-ASR results, cooldown marking and local fallback cannot drift apart.
     */
    private void handleCapturedPcm(byte[] pcm, Throwable error, NativeQuickRecord target, String cookie, String trace,
                                   long releasedAt, long recordedAt, String glmOwner, boolean forceLocal,
                                   java.util.function.BooleanSupplier cancelled) {
        boolean signedIn = hasSessionCookie(cookie);
        if (signedIn) performance.recordDuration("speech", "asr_audio_capture", releasedAt - recordedAt,
                error == null ? 200 : 0, trace);
        if (error != null || pcm == null || pcm.length < PcmRecorder.RATE * 2 / 5) {
            voiceSession = null;
            target.showError(error != null ? "录音中断，请重试。" : "录音太短，请再说一次。");
            recordCaptureResult("speech", "speech_result", releasedAt, error == null ? 422 : 0, cookie, trace);
            return;
        }
        if (cancelled.getAsBoolean() || !captureIsCurrent(target, cookie)) return;
        if (forceLocal || !signedIn || getSystemService(android.net.ConnectivityManager.class).getActiveNetwork() == null) {
            transcribeLocally(pcm, cancelled, target, releasedAt, cookie, trace);
            return;
        }
        voiceNetwork.execute(() -> {
            if (cancelled.getAsBoolean()) return;
            if (glmOwner == null) {
                String result = baiduVoice.transcribe(pcm, cookie, trace, cancelled);
                runOnUiThread(() -> {
                    if (cancelled.getAsBoolean() || !captureIsCurrent(target, cookie)) return;
                    if (result.isEmpty()) transcribeLocally(pcm, cancelled, target, releasedAt, cookie, trace);
                    else {
                        voiceSession = null;
                        if (target.setTranscript(result, "百度云"))
                            recordCaptureResult("speech", "speech_result", releasedAt, 200, cookie, trace);
                    }
                });
                return;
            }
            if (!glmOwner.equals(sessionOwner) || !NativeGlmSettings.usesPersonalAsr(this, glmOwner)) {
                runOnUiThread(() -> {
                    if (cancelled.getAsBoolean() || !captureIsCurrent(target, cookie)) return;
                    transcribeLocally(pcm, cancelled, target, releasedAt, cookie, trace);
                });
                return;
            }
            String key;
            try {
                key = OfflineStore.loadPersonalGlmKey(this, glmOwner);
            } catch (Exception failure) {
                // A local key read failure never reached the provider, so it must not arm the cooldown.
                runOnUiThread(() -> {
                    if (cancelled.getAsBoolean() || !captureIsCurrent(target, cookie)) return;
                    transcribeLocally(pcm, cancelled, target, releasedAt, cookie, trace);
                });
                return;
            }
            PersonalAsrPolicy.Outcome outcome;
            try {
                outcome = NativeGlmVoice.transcribe(pcm, key, trace, performance, cancelled);
            } catch (Exception failure) {
                outcome = cancelled.getAsBoolean() ? PersonalAsrPolicy.cancelled() : PersonalAsrPolicy.failure(0);
            }
            if (cancelled.getAsBoolean() || outcome.kind() == PersonalAsrPolicy.Kind.CANCELLED) {
                if (BuildConfig.DEBUG) android.util.Log.i("VoiceCooldown",
                        "cancelled; cooldown=" + NativeGlmSettings.personalAsrCooling(this, glmOwner));
                return;
            }
            if (outcome.triggersCooldown()) {
                NativeGlmSettings.markPersonalAsrFailure(this, glmOwner);
            } else if (outcome.kind() == PersonalAsrPolicy.Kind.INVALID_INPUT) {
                if (BuildConfig.DEBUG) android.util.Log.i("VoiceCooldown",
                        "invalid status=" + outcome.status() + "; cooldown=" + NativeGlmSettings.personalAsrCooling(this, glmOwner));
            }
            if (BuildConfig.DEBUG) android.util.Log.i("VoiceCooldown",
                    "outcome=" + outcome.kind() + " status=" + outcome.status()
                            + " cooldown=" + NativeGlmSettings.personalAsrCooling(this, glmOwner));
            if (outcome.success()) {
                final String recognized = outcome.text();
                runOnUiThread(() -> {
                    if (cancelled.getAsBoolean() || !captureIsCurrent(target, cookie)) return;
                    voiceSession = null;
                    if (target.setTranscript(recognized, "智谱直连"))
                        recordCaptureResult("speech", "speech_result", releasedAt, 200, cookie, trace);
                });
                return;
            }
            // Failure (cooldown armed) and invalid input both fall back to the on-device model.
            runOnUiThread(() -> {
                if (cancelled.getAsBoolean() || !captureIsCurrent(target, cookie)) return;
                transcribeLocally(pcm, cancelled, target, releasedAt, cookie, trace);
            });
        });
    }

    private void transcribeLocally(byte[] pcm, java.util.function.BooleanSupplier cancelled, NativeQuickRecord target,
                                   long releasedAt, String cookie, String trace) {
        target.showLocalTranscription();
        long started = SystemClock.elapsedRealtime();
        localSpeech.transcribe(pcm, cancelled, result -> runOnUiThread(() -> {
            if (cancelled.getAsBoolean() || !captureIsCurrent(target, cookie)) return;
            voiceSession = null;
            int status = result.error() != null ? 0 : result.text().isEmpty() ? 422 : 200;
            LocalSpeechRecognizer.PhaseTimes phases = result.phases();
            if (hasSessionCookie(cookie)) {
                if (phases.modelInitNs() > 0) performance.recordDuration(
                        "speech", "asr_model_init", phases.modelInitNs() / 1_000_000d, status, trace);
                if (phases.streamDecodeNs() > 0) performance.recordDuration(
                        "speech", "asr_stream_decode", phases.streamDecodeNs() / 1_000_000d, status, trace);
                if (phases.finalDecodeNs() > 0) performance.recordDuration(
                        "speech", "asr_final_decode", phases.finalDecodeNs() / 1_000_000d, status, trace);
                performance.record("speech", "asr_zipformer_fallback", started, status, trace);
            }
            if (status == 200) target.setTranscript(result.text(), "本机");
            else target.showError(result.error() == null ? "没有听清，请重试或直接输入。" : result.error());
            recordCaptureResult("speech", "speech_result", releasedAt, status, cookie, trace);
        }));
    }

    private void cancelVoiceInput() {
        syncHandler.removeCallbacks(voiceLevelTick);
        PcmRecorder session = voiceSession;
        voiceSession = null;
        voiceGlmOwner = null;
        voiceForceLocal = false;
        if (session != null) session.stop();
        if (voiceCapture != null) voiceCapture.reset();
    }

    private void interpretText(String text) {
        long started = SystemClock.elapsedRealtime();
        NativeQuickRecord capture = quickRecord;
        String transcript = capture == null ? "" : capture.voiceTranscript();
        boolean fromVoice = !transcript.isEmpty();
        boolean attach = fromVoice && capture != null && capture.attachTranscript();
        String trace = fromVoice && capture.voiceTrace() != null ? capture.voiceTrace() : NativePerformance.traceId();
        String node = fromVoice ? "voice_interpret" : "event_interpret";
        boolean cloudParser = NativeGlmSettings.usesCloudParser(this);
        String cookie = cloudParser ? CookieManager.getInstance().getCookie(ORIGIN) : null;
        JSONObject profile = currentSnapshot == null ? null : currentSnapshot.optJSONObject("profile");
        String workStart = NativeDashboard.workTime(profile, "workday_start", "08:00").toString();
        String workEnd = NativeDashboard.workTime(profile, "workday_end", "18:00").toString();
        java.time.ZonedDateTime now = java.time.ZonedDateTime.now(java.time.ZoneId.of("Asia/Shanghai"));
        if (!cloudParser || !hasSessionCookie(cookie)) {
            previewLocal(text, now, workStart, workEnd, capture, transcript, attach, node, cloudParser);
            return;
        }
        executor.execute(() -> {
            HttpURLConnection connection = null;
            int status = 0;
            long serverStarted = 0;
            try {
                String csrf = currentCsrf(cookie, 8000, trace);
                if (csrf == null) throw new IllegalStateException("登录已过期");
                String owner = sessionOwner;
                boolean configured = OfflineStore.hasPersonalGlmKey(this, owner);
                JSONObject personal = null;
                if (configured && cookie.equals(CookieManager.getInstance().getCookie(ORIGIN))) {
                    long personalStarted = SystemClock.elapsedRealtime();
                    try {
                        String key = OfflineStore.loadPersonalGlmKey(this, owner);
                        if (NativePersonalGlm.validKey(key)) personal = NativePersonalGlm.parse(key, text);
                    } catch (Exception ignored) {
                        // Keep the shared parser available when the personal provider fails.
                    } finally {
                        performance.record(node, "event_personal_glm", personalStarted, personal == null ? 0 : 200, trace);
                    }
                }
                if (!cookie.equals(CookieManager.getInstance().getCookie(ORIGIN))) return;
                serverStarted = SystemClock.elapsedRealtime();
                connection = (HttpURLConnection) new URL(ORIGIN + "/api/mobile/v1/events/interpret").openConnection();
                connection.setRequestMethod("POST");
                connection.setRequestProperty("Cookie", cookie);
                connection.setRequestProperty("X-CSRF-Token", csrf);
                connection.setRequestProperty("X-Awesome-Client", "android");
                NativePerformance.attachTrace(connection, trace);
                if (personal != null) connection.setRequestProperty("X-Awesome-Parser", "rules");
                if (fromVoice) connection.setRequestProperty("X-Awesome-Capture", "voice");
                connection.setRequestProperty("Content-Type", "application/json; charset=UTF-8");
                connection.setConnectTimeout(10000);
                connection.setReadTimeout(20000);
                connection.setDoOutput(true);
                JSONObject body = new JSONObject()
                        .put("text", text)
                        .put("timezone", "Asia/Shanghai")
                        .put("now", now.toOffsetDateTime().toString())
                        .put("workday_start", workStart)
                        .put("workday_end", workEnd);
                try (OutputStream output = connection.getOutputStream()) {
                    output.write(body.toString().getBytes(StandardCharsets.UTF_8));
                }
                status = connection.getResponseCode();
                if (status == 401 || status == 403 || status == 303) {
                    throw new IllegalStateException("登录已过期，请重新登录");
                }
                if (status != 200) {
                    String detail = "";
                    try { detail = new JSONObject(readResponse(connection.getErrorStream())).optString("detail", ""); }
                    catch (Exception ignored) { }
                    throw new IllegalStateException(detail.isEmpty()
                            ? (status == 429 ? "解析太频繁，请稍后再试" : "暂时无法解析，请改用表单")
                            : detail);
                }
                JSONObject response = new JSONObject(readResponse(connection.getInputStream()));
                performance.record(node, "event_server_http", serverStarted, 200, trace);
                serverStarted = 0;
                JSONObject draft = response.optJSONObject("draft");
                if (draft == null) throw new IllegalStateException("解析结果为空，请改用表单");
                String engine = response.optString("engine");
                if (personal != null) {
                    long mergeStarted = SystemClock.elapsedRealtime();
                    draft = NativePersonalGlm.merge(personal, text, draft);
                    performance.record(node, "event_personal_merge", mergeStarted, 200, trace);
                    engine = "personal_glm";
                }
                boolean enhanced = "personal_glm".equals(engine);
                String fallback = "rules".equals(engine) && !response.isNull("fallback_reason")
                        ? response.optString("fallback_reason", "") : "";
                JSONObject meta = new JSONObject(draft.toString()).put("engine", engine)
                        .put("capture_node", node);
                if (fromVoice) meta.put("voice_transcript", transcript).put("voice_attach", attach);
                JSONObject form = new JSONObject(draft.toString());
                form.put("type", draft.optString("event_type", "personal"));
                if (fromVoice) form.put("note", VoiceNote.compose(NativeWorkspace.value(draft, "note"), transcript, attach));
                runOnUiThread(() -> {
                    if (!captureIsCurrent(capture, cookie)) return;
                    if (capture != null) capture.dismissNow();
                    activeTab = ADD_TAB;
                    updateNavigation();
                    eventScreen.showInterpreted(form, "快速记录", meta);
                    showEventScreen();
                    if (enhanced) Toast.makeText(this, "已使用本机配置的个人 GLM", Toast.LENGTH_SHORT).show();
                    else if (!fallback.isEmpty()) showGlmFallback(owner, configured, fallback);
                    recordCaptureResult(node, "draft_result", started, 200, cookie, trace);
                });
            } catch (Exception error) {
                String message = error.getMessage();
                int failure = status >= 400 ? status : 0;
                runOnUiThread(() -> {
                    if (!captureIsCurrent(capture, cookie)) return;
                    if (failure == 0 || failure == 401 || failure == 403 || failure == 429 || failure >= 500) {
                        previewLocal(text, now, workStart, workEnd, capture, transcript, attach, node, true);
                        return;
                    }
                    if (capture != null) capture.showError(message == null
                            ? "暂时无法解析，请改用表单" : message);
                    else Toast.makeText(this, message == null ? "解析失败，请重试" : message,
                            Toast.LENGTH_LONG).show();
                    recordCaptureResult(node, "draft_result", started, failure, cookie, trace);
                });
            } finally {
                if (serverStarted != 0) performance.record(node, "event_server_http", serverStarted,
                        status >= 400 ? status : 0, trace);
                if (connection != null) connection.disconnect();
            }
        });
    }

    // The local route runs independently of the network executor (which can be blocked on sync).
    private void previewLocal(String text, java.time.ZonedDateTime now, String workStart, String workEnd,
                              NativeQuickRecord capture, String transcript, boolean attach, String node, boolean fallback) {
        String owner = sessionOwner;
        submit(localWrites, () -> {
            try {
                JSONObject draft = LocalEventParser.parse(text, now, workStart, workEnd);
                JSONObject meta = new JSONObject(draft.toString()).put("engine", "local_rules").put("capture_node", node);
                if (!transcript.isEmpty()) meta.put("voice_transcript", transcript).put("voice_attach", attach);
                draft.put("type", draft.getString("event_type"));
                if (!transcript.isEmpty()) {
                    String note = VoiceNote.compose(NativeWorkspace.value(draft, "note"), transcript, attach);
                    if (!note.isEmpty()) draft.put("note", note);
                }
                runOnUiThread(() -> {
                    if (!localCaptureCurrent(capture, owner)) return;
                    capture.dismissNow();
                    activeTab = ADD_TAB;
                    updateNavigation();
                    eventScreen.showInterpreted(draft, "快速记录", meta);
                    showEventScreen();
                    if (fallback) Toast.makeText(this, "云端不可用，已使用本机规则", Toast.LENGTH_SHORT).show();
                });
            } catch (Exception error) {
                runOnUiThread(() -> {
                    if (localCaptureCurrent(capture, owner))
                        capture.showError(error instanceof IllegalArgumentException ? error.getMessage()
                                : "无法识别这段安排，请核对文字或手动填写。");
                });
            }
        });
    }

    private boolean localCaptureCurrent(NativeQuickRecord capture, String owner) {
        return !isFinishing() && !isDestroyed() && java.util.Objects.equals(owner, sessionOwner)
                && capture != null && capture == quickRecord && capture.isShowing();
    }

    private boolean captureIsCurrent(NativeQuickRecord capture, String cookie) {
        return !isFinishing() && !isDestroyed() && java.util.Objects.equals(cookie, CookieManager.getInstance().getCookie(ORIGIN))
                && capture == quickRecord && (capture == null || capture.isShowing());
    }

    private void showGlmFallback(String owner, boolean configured, String reason) {
        FrameLayout parent = (FrameLayout) eventScreen.getParent();
        LinearLayout notice = new LinearLayout(this);
        notice.setGravity(Gravity.CENTER_VERTICAL);
        notice.setPadding(dp(12), dp(8), dp(8), dp(8));
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(0xff1b373a);
        shape.setCornerRadius(dp(16));
        notice.setBackground(shape);
        notice.setElevation(dp(8));

        TextView message = new TextView(this);
        String state = switch (reason) {
            case "rate_limited" -> "共享 GLM 被上游限流";
            case "busy" -> "共享 GLM 正在处理其他请求";
            case "timeout" -> "共享 GLM 响应超时";
            case "invalid_result" -> "共享 GLM 结果未通过校验";
            default -> "共享 GLM 暂不可用";
        };
        message.setText((configured ? "个人 GLM 暂不可用。" : state + "。")
                + "已用规则解析，可在「我的 → 模型与解析」" + (configured ? "检查 Key。" : "配置个人 Key。"));
        message.setTextColor(Color.WHITE);
        message.setTextSize(13);
        message.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        notice.addView(message, new LinearLayout.LayoutParams(0, -2, 1));
        Button action = NativeButtons.make(this, configured ? "检查 Key" : "去配置", NativeButtons.Role.TONAL);
        action.setOnClickListener(view -> {
            hideGlmNotice();
            NativeGlmSettings.show(this, owner, () -> {});
        });
        LinearLayout.LayoutParams buttonSlot = new LinearLayout.LayoutParams(-2, -2);
        buttonSlot.setMarginStart(dp(8));
        notice.addView(action, buttonSlot);
        FrameLayout.LayoutParams slot = new FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM);
        slot.setMargins(dp(12), 0, dp(12), dp(70));
        parent.addView(notice, slot);
        glmNotice = notice;
        notice.postDelayed(() -> { if (glmNotice == notice) hideGlmNotice(); }, 6500);
    }

    private void hideGlmNotice() {
        if (glmNotice == null) return;
        if (glmNotice.getParent() instanceof android.view.ViewGroup parent) parent.removeView(glmNotice);
        glmNotice = null;
    }

    private void writeEventRequest(String method, String id, JSONObject payload) {
        writeEventRequest(method, id, payload, null);
    }

    private void writeEventRequest(String method, String id, JSONObject payload, JSONObject original) {
        boolean hasSession = hasSessionCookie(CookieManager.getInstance().getCookie(ORIGIN));
        OfflineSavePolicy.SaveDecision decision = OfflineSavePolicy.saveDecision(pendingSaveChecking, hasSession);
        if (decision == OfflineSavePolicy.SaveDecision.WAIT_FOR_CHECK) {
            if (BuildConfig.DEBUG) android.util.Log.i("OfflineState",
                    "save blocked: pending owner check in progress, queued=false");
            Toast.makeText(this, "正在确认登录账号，请稍候再保存", Toast.LENGTH_SHORT).show();
            return;
        }
        if (decision == OfflineSavePolicy.SaveDecision.LOGIN) {
            requireLoginForUnsavedChange();
            return;
        }
        JSONObject snapshot = currentSnapshot;
        if (snapshot == null || snapshot.isNull("user_id")) {
            Toast.makeText(this, "请先同步日程", Toast.LENGTH_SHORT).show();
            return;
        }
        try {
            String owner = snapshot.getString("user_id");
            String operation = java.util.UUID.randomUUID().toString();
            JSONObject command = new JSONObject();
            if ("POST".equals(method) || "PUT".equals(method)) {
                JSONObject input = new JSONObject(payload.toString());
                input.put("type", input.remove("event_type"));
                Object raw = input.remove("raw_invitation");
                if (raw != null) {
                    input.put("raw_text", raw);
                    input.put("source", "invitation");
                }
                // Use the form's original event, never the latest synchronized snapshot.
                if (id != null && original != null) command.put("base_event", NativeOutbox.editBase(original));
                command.put("event", input);
                command.put("action", id == null ? "create" : "edit");
            } else {
                command.put("action", "DELETE".equals(method) ? "delete" : "completion");
                if ("COMPLETE".equals(method)) {
                    command.put("completed", payload.getBoolean("completed"));
                    if (!payload.isNull("completion_note")) command.put("completion_note", payload.getString("completion_note"));
                }
            }
            String[] target = id == null ? null : id.split("~", 2);
            JSONObject event = command.optJSONObject("event");
            String source = event == null ? "" : event.optString("source_idea_id", "");
            String key = source.isEmpty() ? "calendar:" + owner + ":" + operation : "idea:" + owner + ":" + source;
            command.put("event_id", target == null ? deterministicId(key) : target[0]);
            if (target != null && target.length == 2 && "COMPLETE".equals(method))
                command.put("occurrence_day", target[1]);
            int review = id == null && "POST".equals(method) ? eventScreen.correctionMask(payload) : -1;
            String node = eventScreen.interpretationNode();
            sendCalendarCommand(owner, operation, command, id, () -> {
                if (review < 0) return;
                performance.recordDraftCorrection(node, review);
                String cookie = CookieManager.getInstance().getCookie(ORIGIN);
                if (cookie != null && cookie.equals(sessionCookie)) performance.flush(cookie, sessionCsrf);
            });
        } catch (Exception error) {
            Toast.makeText(this, "无法准备日程修改", Toast.LENGTH_SHORT).show();
        }
    }

    /**
     * The save entry point when no session exists: say clearly that the edit is not saved, keep any
     * open form, and only open the login page after the user chooses to sign in.
     */
    private void requireLoginForUnsavedChange() {
        boolean formOpen = eventScreen != null && eventScreen.getVisibility() == View.VISIBLE
                && eventScreen.isEditingForm();
        String saveLabel = formOpen ? eventScreen.saveLabel() : "";
        JSONObject snapshot = currentSnapshot;
        String owner = snapshot == null ? "" : snapshot.optString("user_id", "");
        if (owner.isEmpty()) owner = OfflineStore.prefs(this).getString("user_id", "");
        if (owner.isEmpty() && sessionOwner != null) owner = sessionOwner;
        pendingSaveChecking = false;
        pendingSave = new PendingSave(owner, formOpen, saveLabel);
        if (BuildConfig.DEBUG) android.util.Log.i("OfflineState",
                "save blocked: session expired, formOpen=" + formOpen + ", label=" + saveLabel + ", queued=false");
        new AlertDialog.Builder(this)
                .setTitle(OfflineSavePolicy.UNSAVED_TITLE)
                .setMessage(OfflineSavePolicy.unsavedMessage(formOpen, saveLabel))
                .setNegativeButton("取消", null)
                .setPositiveButton("去登录", (dialog, which) -> showNativeAuth("login"))
                .show();
    }

    private static String deterministicId(String operation) throws Exception {
        java.util.UUID namespace = java.util.UUID.fromString("6ba7b811-9dad-11d1-80b4-00c04fd430c8");
        java.nio.ByteBuffer buffer = java.nio.ByteBuffer.allocate(16).putLong(namespace.getMostSignificantBits())
                .putLong(namespace.getLeastSignificantBits());
        java.security.MessageDigest digest = java.security.MessageDigest.getInstance("SHA-1");
        digest.update(buffer.array());
        byte[] hash = digest.digest(operation.getBytes(StandardCharsets.UTF_8));
        hash[6] = (byte) ((hash[6] & 0x0f) | 0x50);
        hash[8] = (byte) ((hash[8] & 0x3f) | 0x80);
        java.nio.ByteBuffer result = java.nio.ByteBuffer.wrap(hash);
        return new java.util.UUID(result.getLong(), result.getLong()).toString();
    }

    private void sendCalendarCommand(String owner, String operation, JSONObject command, String occurrenceId,
                                     Runnable afterSave) {
        String replacing = failedEventOperation;
        enqueueNative(owner, operation, "events", command, replacing, () -> {
            if (afterSave != null) afterSave.run();
            if (java.util.Objects.equals(replacing, failedEventOperation)) failedEventOperation = null;
            if ("completion".equals(command.optString("action")) && occurrenceId != null) {
                showEventFromSnapshot(occurrenceId);
            } else {
                JSONObject event = command.optJSONObject("event");
                if (event != null && dashboard.getVisibility() != View.VISIBLE) {
                    try {
                        dashboard.showSavedEvent(OffsetDateTime.parse(event.optString("start_at"))
                                .atZoneSameInstant(CalendarProjection.DISPLAY_ZONE));
                    } catch (java.time.format.DateTimeParseException ignored) {
                        // 服务端时间格式异常时只跳过定位，不影响本机保存结果。
                    }
                }
                activeTab = CALENDAR_TAB;
                updateNavigation();
                showNative(true);
            }
            String message = "priority".equals(command.optString("action"))
                    ? "优先级已调整为 " + command.optInt("priority") : "已保存到本机，等待同步";
            Toast.makeText(this, message, Toast.LENGTH_SHORT).show();
        });
    }

    private void enqueueNative(String owner, String operation, String resource, JSONObject command, Runnable displayed) {
        enqueueNative(owner, operation, resource, command, null, displayed);
    }

    /** 销毁后线程池已关闭，排队中的任务再次提交会抛 RejectedExecutionException。 */
    private void submit(java.util.concurrent.Executor pool, Runnable task) {
        try {pool.execute(task);}
        catch (java.util.concurrent.RejectedExecutionException ignored) { }
    }

    private void enqueueNative(String owner, String operation, String resource, JSONObject command, String replacing, Runnable displayed) {
        if (pendingSaveChecking) {
            if (BuildConfig.DEBUG) android.util.Log.i("OfflineState",
                    "enqueue blocked: pending owner check in progress");
            runOnUiThread(() -> Toast.makeText(this, "正在确认登录账号，请稍候再操作", Toast.LENGTH_SHORT).show());
            return;
        }
        submit(localWrites, () -> {
            try {
                synchronized (nativeStateLock) {
                    if (pendingSaveChecking) {
                        if (BuildConfig.DEBUG) android.util.Log.i("OfflineState",
                                "enqueue blocked under lock: pending owner check in progress");
                        return;
                    }
                    JSONObject base = currentSnapshot;
                    if (base == null || !owner.equals(base.optString("user_id"))) return;
                    JSONObject next = new JSONObject(base.toString());
                    if (replacing != null) NativeOutbox.remove(next, replacing);
                    NativeOutbox.enqueue(next, operation, resource, command);
                    persistNative(next);
                    refreshSyncPanel();
                }
                runOnUiThread(() -> {
                    JSONObject current = currentSnapshot;
                    if (current != null && owner.equals(current.optString("user_id"))) displayed.run();
                });
                pushNativeChanges();
            } catch (Exception error) {
                runOnUiThread(() -> Toast.makeText(this, error.getMessage(), Toast.LENGTH_LONG).show());
            }
        });
    }

    private void persistNative(JSONObject updated) throws Exception {
        OfflineStore.save(this, updated);
        currentSnapshot = updated;
        runOnUiThread(() -> {
            if (currentSnapshot == updated) dashboard.setSnapshot(updated);
        });
        try {ReminderScheduler.reschedule(this, updated);}
        catch (Exception error) {android.util.Log.w("NativeReminder", "Cannot reconcile reminders", error);}
    }

    private boolean flushNative(String cookie, String trace) throws Exception {
        JSONObject base = currentSnapshot;
        if (base == null || base.optJSONArray("outbox") == null || base.getJSONArray("outbox").length() == 0) return true;
        JSONObject session = sessionCsrf != null && cookie.equals(sessionCookie)
                ? NativeWorkspace.object("user_id", sessionOwner, "csrf_token", sessionCsrf)
                : readNativeJson("/api/mobile/v1/session", cookie, trace);
        String owner = base.getString("user_id");
        if (!cookie.equals(CookieManager.getInstance().getCookie(ORIGIN))) return false;
        if (!owner.equals(session.optString("user_id"))) {
            runOnUiThread(() -> {
                if (isFinishing() || isDestroyed()) return;
                new AlertDialog.Builder(this).setTitle("账号已切换")
                    .setMessage("上一个账号有未同步修改。可以返回原账号继续同步，也可以清除旧缓存。")
                    .setNegativeButton("登录原账号", (view, button) -> showNativeAuth("login"))
                    .setPositiveButton("清除旧缓存", (view, button) -> {
                        clearAccountDisplay();
                        submit(executor, () -> {
                            try {
                                ReminderScheduler.cancelAll(this);
                                OfflineStore.clear(this);
                            } catch (RuntimeException error) {
                                android.util.Log.w("MainActivity", "Could not clear the local cache", error);
                            }
                            syncSnapshot(true);
                        });
                    }).show();
            });
            return false;
        }
        String csrf = session.getString("csrf_token");
        sessionCookie = cookie;
        sessionOwner = owner;
        sessionCsrf = csrf;
        boolean restart = resumePendingNow.getAndSet(false);
        while (cookie.equals(CookieManager.getInstance().getCookie(ORIGIN))) {
            JSONObject current = currentSnapshot;
            if (current == null || !owner.equals(current.optString("user_id"))) return false;
            JSONObject op = NativeOutbox.next(current);
            if (op == null) return true;
            long delay = op.optLong("next_attempt") - System.currentTimeMillis();
            if (!restart && delay > 0) {scheduleNativeRetry(delay); return false;}
            String operation = op.getString("id");
            String resource = op.getString("kind");
            JSONObject command = op.getJSONObject("command");
            HttpURLConnection connection = null;
            int status = 0;
            String result = "";
            long started = SystemClock.elapsedRealtime();
            String prefix = resource.equals("todos") ? "/api/mobile/v1/todo-sync/" :
                    BASE + (resource.equals("events") ? "/calendar-sync/" : "/idea-sync/");
            try {
                connection = (HttpURLConnection) new URL(ORIGIN + prefix + operation).openConnection();
                connection.setRequestMethod("POST");
                connection.setRequestProperty("Cookie", cookie);
                connection.setRequestProperty("X-CSRF-Token", csrf);
                connection.setRequestProperty("X-Awesome-Client", "android");
                NativePerformance.attachTrace(connection, trace);
                connection.setRequestProperty("Content-Type", "application/json; charset=UTF-8");
                connection.setConnectTimeout(8000);
                connection.setReadTimeout(10000);
                connection.setInstanceFollowRedirects(false);
                connection.setDoOutput(true);
                try (OutputStream output = connection.getOutputStream()) {
                    output.write(command.toString().getBytes(StandardCharsets.UTF_8));
                }
                status = connection.getResponseCode();
                result = readResponse(status == 200 ? connection.getInputStream() : connection.getErrorStream());
            } catch (java.io.IOException ignored) {
                status = 0;
            } finally {
                if (connection != null) connection.disconnect();
                performance.record(NativePerformance.workspaceNode(prefix, "POST"), "request", started, status, trace);
                performance.flush(cookie, csrf);
            }
            synchronized (nativeStateLock) {
                if (!cookie.equals(CookieManager.getInstance().getCookie(ORIGIN)) || currentSnapshot == null ||
                        !owner.equals(currentSnapshot.optString("user_id"))) return false;
                JSONObject next = new JSONObject(currentSnapshot.toString());
                JSONObject sent = NativeOutbox.next(next);
                if (sent == null || !operation.equals(sent.optString("id"))) continue;
                if (status == 200) {
                    JSONObject receipt = new JSONObject(result);
                    if (!owner.equals(receipt.optString("user_id")) || !operation.equals(receipt.optString("operation_id")))
                        throw new java.io.IOException("回执与操作不匹配");
                    NativeOutbox.acknowledge(next, sent, receipt);
                    persistNative(next);
                    OfflineStore.setSyncFlag(this, SyncStatus.calendarConfirmedKey(owner), true);
                    refreshSyncPanel();
                    continue;
                }
                if (status == 401 || status == 403 || status == 303) {
                    sessionCsrf = null;
                    runOnUiThread(() -> {
                        if (cookie.equals(CookieManager.getInstance().getCookie(ORIGIN))) expireSession();
                    });
                    return false;
                }
                if (status == 400 || status == 404 || status == 409 || status == 412 || status == 422) {
                    String reason = "";
                    try {
                        JSONObject failure = new JSONObject(result);
                        JSONObject detail = failure.optJSONObject("detail");
                        reason = detail == null ? failure.optString("detail") : detail.optString("message");
                        JSONArray conflicts = failure.optJSONArray("conflicts");
                        if (NativeOutbox.retryOverlappingSave(sent, status, conflicts)) {
                            persistNative(next);
                            java.util.List<String> titles = new java.util.ArrayList<>();
                            for (int i = 0; i < Math.min(3, conflicts.length()); i++) titles.add(conflicts.optString(i));
                            boolean creating = "create".equals(sent.getJSONObject("command").optString("action"));
                            String notice = (creating ? "新建的日程与" : "修改后的日程与") + String.join("、", titles)
                                    + (conflicts.length() > 3 ? "等" : "") + "有所重叠";
                            runOnUiThread(() -> {
                                if (currentSnapshot != null && owner.equals(currentSnapshot.optString("user_id")))
                                    Toast.makeText(this, notice, Toast.LENGTH_LONG).show();
                            });
                            continue;
                        }
                        if (conflicts != null) for (int i = 0; i < conflicts.length(); i++) reason += "\n" + conflicts.optString(i);
                    } catch (org.json.JSONException ignored) { }
                    if (status == 412 && reason.isEmpty()) reason = "其他设备已修改同一字段，请核对最新日程。";
                    NativeOutbox.fail(next, sent, status, reason);
                    persistNative(next);
                    refreshSyncPanel();
                    JSONObject failedCommand = sent.getJSONObject("command");
                    if ("events".equals(sent.optString("kind")) && failedCommand.has("event"))
                        runOnUiThread(() -> showCalendarSaveFailure(owner, sent));
                    continue;
                }
                int attempts = sent.optInt("attempts") + 1;
                long backoff = Math.min(300000, 1000L << Math.min(attempts - 1, 9));
                sent.put("attempts", attempts).put("next_attempt", System.currentTimeMillis() + backoff);
                persistNative(next);
                scheduleNativeRetry(backoff);
                return false;
            }
        }
        return false;
    }

    private final android.os.Handler syncHandler = new android.os.Handler(android.os.Looper.getMainLooper());
    private final NativeCalendarEvents calendarEvents =
            new NativeCalendarEvents(ORIGIN, syncHandler, this::calendarRevisionReceived);
    private final Runnable retryNative = () -> { if (!isDestroyed()) pushNativeChanges(); };

    private void startForegroundCalendar() {
        if (!calendarForeground || isFinishing() || isDestroyed()) return;
        String cookie = CookieManager.getInstance().getCookie(ORIGIN);
        CalendarRevision latest = notifiedCalendarRevision;
        if (latest != null && !latest.cookie().equals(cookie)) {
            notifiedCalendarRevision = null;
            appliedCalendarRevision = null;
            retriedCalendarRevision = null;
        }
        if (hasSessionCookie(cookie)) calendarEvents.start(cookie);
        else calendarEvents.stop();
    }

    private void calendarRevisionReceived(String cookie, String value) {
        if (isFinishing() || isDestroyed() || !cookie.equals(CookieManager.getInstance().getCookie(ORIGIN)))
            return;
        CalendarRevision revision = new CalendarRevision(cookie, value);
        notifiedCalendarRevision = revision;
        if (!revision.equals(appliedCalendarRevision)) syncSnapshot(true);
    }

    private void retryCalendarRefresh(CalendarRevision revision) {
        if (!calendarForeground || revision.equals(retriedCalendarRevision) || !calendarRefreshPending(revision)) return;
        retriedCalendarRevision = revision;
        syncHandler.postDelayed(() -> {
            if (calendarForeground && calendarRefreshPending(revision)
                    && revision.cookie().equals(CookieManager.getInstance().getCookie(ORIGIN))) syncSnapshot(true);
        }, 3_000);
    }

    private boolean calendarRefreshPending(CalendarRevision revision) {
        return revision.equals(notifiedCalendarRevision) && !revision.equals(appliedCalendarRevision);
    }

    private void pushNativeChanges() {
        String cookie = CookieManager.getInstance().getCookie(ORIGIN);
        if (!hasSessionCookie(cookie)) return;
        submit(executor, () -> {
            try {
                if (flushNative(cookie, NativePerformance.traceId())) {
                    CalendarRevision revision = notifiedCalendarRevision;
                    if (revision != null && cookie.equals(revision.cookie()) && calendarRefreshPending(revision))
                        syncSnapshot(true);
                }
            }
            catch (NativeSessionExpired error) {runOnUiThread(this::expireSession);}
            catch (Exception error) {scheduleNativeRetry(30_000);}
        });
    }

    private void startBackgroundSync() {
        if (acceptanceHoldSync) return;
        if (!hasSessionCookie(CookieManager.getInstance().getCookie(ORIGIN))) {
            stopBackgroundSync();
            return;
        }
        SyncBridge.set(() -> {
            if (isFinishing() || isDestroyed()) return;
            flushBaguFavorites();
            CalendarRevision latest = notifiedCalendarRevision;
            if (!calendarEvents.isLive() || latest == null || !latest.equals(appliedCalendarRevision)
                    || fullNativeRefresh.get() || !latest.cookie().equals(CookieManager.getInstance().getCookie(ORIGIN))) {
                syncSnapshot(true);
                return;
            }
            JSONObject snapshot = currentSnapshot;
            JSONArray outbox = snapshot == null ? null : snapshot.optJSONArray("outbox");
            if (outbox != null && outbox.length() > 0) pushNativeChanges();
        });
        SyncJobService.schedule(this);
    }

    private void stopBackgroundSync() {
        SyncBridge.clear();
        SyncJobService.cancel(this);
    }

    private void scheduleNativeRetry(long delay) {
        syncHandler.removeCallbacks(retryNative);
        syncHandler.postDelayed(retryNative, delay);
    }

    private void showPendingChanges() {
        JSONObject snapshot = currentSnapshot;
        JSONArray queue = snapshot == null ? null : snapshot.optJSONArray("outbox");
        String owner = syncOwner(snapshot);
        JSONArray baguItems = new JSONArray();
        if (!owner.isEmpty()) {
            try { baguItems = NativeBaguStore.batch(this, owner); }
            catch (Exception ignored) { }
        }
        final JSONArray bagu = baguItems;
        int outboxCount = queue == null ? 0 : queue.length();
        int baguCount = bagu.length();
        int baguTotal = Math.max(baguCount, owner.isEmpty() ? 0 : NativeBaguStore.pendingCount(this, owner));
        int remainingBagu = Math.max(0, baguTotal - baguCount);
        if (outboxCount == 0 && baguTotal == 0) {
            // Only claim nothing is pending when the calendar snapshot and the favorite queue are known.
            String message = snapshot == null
                    ? "本机尚无日历快照，暂时无法确认待同步修改。"
                    : "没有待同步修改。日程/待办与八股收藏均无待提交项。";
            new AlertDialog.Builder(this).setMessage(message).setPositiveButton("关闭", null).show();
            return;
        }
        String[] labels = new String[outboxCount + baguCount + (remainingBagu > 0 ? 1 : 0)];
        for (int i = 0; i < outboxCount; i++) {
            JSONObject op = queue.optJSONObject(i), command = op.optJSONObject("command");
            JSONObject event = command.optJSONObject("event");
            String title = event == null ? command.optString("title", "本地修改") : event.optString("title");
            boolean failed = "failed".equals(op.optString("state"));
            String error = op.optString("error", "");
            labels[i] = title + " · " + (failed ? "失败" + (error.isEmpty() ? "" : "：" + error) : "待同步");
        }
        for (int i = 0; i < baguCount; i++) {
            JSONObject intent = bagu.optJSONObject(i);
            JSONObject card = intent == null ? null : intent.optJSONObject("card");
            String title = card == null ? "收藏变更" : card.optString("question", "收藏变更");
            labels[outboxCount + i] = "八股收藏 · " + title + " · 待同步";
        }
        if (remainingBagu > 0)
            labels[outboxCount + baguCount] = "八股收藏 · 还有 " + remainingBagu + " 条待同步（最多列出 "
                    + NativeBaguStore.BATCH + " 条）";
        new AlertDialog.Builder(this).setTitle("待同步修改").setNegativeButton("关闭", null)
                .setItems(labels, (dialog, which) -> {
                    if (which < outboxCount) managePending(queue.optJSONObject(which));
                    else if (which < outboxCount + baguCount)
                        showBaguPendingDetail(bagu.optJSONObject(which - outboxCount));
                    else showBaguOverflow(remainingBagu);
                }).show();
    }

    private void showBaguOverflow(int remaining) {
        new AlertDialog.Builder(this).setTitle("八股收藏待同步")
                .setMessage("当前列表最多详细列出 " + NativeBaguStore.BATCH + " 条收藏变更；其余 " + remaining
                        + " 条同样已保存在本机，联网后会自动上传，也可以立即同步。")
                .setNegativeButton("关闭", null)
                .setPositiveButton("立即同步", (dialog, which) -> {
                    flushBaguFavorites();
                    pushNativeChanges();
                    Toast.makeText(this, "正在同步…", Toast.LENGTH_SHORT).show();
                }).show();
    }

    private void showBaguPendingDetail(JSONObject intent) {
        JSONObject card = intent == null ? null : intent.optJSONObject("card");
        String question = card == null ? "收藏变更" : card.optString("question", "收藏变更");
        boolean marked = intent == null || intent.optBoolean("marked", true);
        new AlertDialog.Builder(this).setTitle("八股收藏待同步")
                .setMessage(question + "\n\n" + (marked ? "已收藏" : "已取消收藏")
                        + "：变更已保存在本机，联网后会自动上传；也可以立即同步。")
                .setNegativeButton("关闭", null)
                .setPositiveButton("立即同步", (dialog, which) -> {
                    flushBaguFavorites();
                    pushNativeChanges();
                    Toast.makeText(this, "正在同步…", Toast.LENGTH_SHORT).show();
                }).show();
    }

    /** Owner for local queue reads: current snapshot first, then the persisted cache owner. */
    private String syncOwner(JSONObject snapshot) {
        String owner = snapshot == null ? "" : snapshot.optString("user_id", "");
        if (owner.isEmpty()) owner = OfflineStore.prefs(this).getString("user_id", "");
        return owner;
    }

    /** Keep the account page's per-category sync rows current while it is visible. */
    private void refreshSyncPanel() {
        if (isFinishing() || isDestroyed()) return;
        runOnUiThread(() -> {
            if (!isDestroyed() && accountScreen != null
                    && accountScreen.view().getVisibility() == View.VISIBLE)
                accountScreen.refreshSync(currentSnapshot);
        });
    }

    private void managePending(JSONObject selected) {
        boolean failed = "failed".equals(selected.optString("state"));
        AlertDialog.Builder dialog = new AlertDialog.Builder(this).setTitle("本地修改")
                .setMessage(selected.optString("error", "修改已保存在本机"))
                .setNegativeButton("返回", (view, button) -> showPendingChanges());
        boolean conflict = selected.optInt("status") == 409 && selected.optJSONObject("command").has("event");
        dialog.setPositiveButton("重试", (view, button) ->
                changePending(selected.optString("id"), false, conflict));
        if (failed) {
            JSONObject command = selected.optJSONObject("command");
            JSONObject draft = command.optJSONObject("event");
            if (draft == null) dialog.setNeutralButton("放弃本次修改", (view, button) ->
                    changePending(selected.optString("id"), true, false));
            else dialog.setNeutralButton("管理草稿", (view, button) -> new AlertDialog.Builder(this)
                    .setTitle(draft.optString("title"))
                    .setItems(new String[]{"修改草稿", "放弃本次修改"}, (options, index) -> {
                        if (index == 1) changePending(selected.optString("id"), true, false);
                        else {
                            failedEventOperation = selected.optString("id");
                            eventScreen.showDraft(draft, "create".equals(command.optString("action"))
                                    ? null : command.optString("event_id"), command.optJSONObject("base_event"));
                            showEventScreen();
                        }
                    }).show());
        }
        dialog.show();
    }

    private void showCalendarSaveFailure(String owner, JSONObject operation) {
        JSONObject snapshot = currentSnapshot;
        if (isFinishing() || isDestroyed() || !hasWindowFocus() || activeTab != CALENDAR_TAB
                || snapshot == null || !owner.equals(snapshot.optString("user_id"))) return;
        JSONObject command = operation.optJSONObject("command");
        JSONObject draft = command.optJSONObject("event");
        String id = operation.optString("id");
        boolean conflict = operation.optInt("status") == 409;
        boolean stale = operation.optInt("status") == 412;
        AlertDialog.Builder dialog = new AlertDialog.Builder(this)
                .setTitle(conflict ? "日程时间重叠" : stale ? "日程修改冲突" : "日程未能同步")
                .setMessage(draft.optString("title") + "\n" + (conflict ? "该时段已有日程，服务端仍拒绝保存。草稿已保留，可以修改时间后重试。"
                        : stale ? operation.optString("error") + "\n草稿已保留，请核对最新日程后再修改。"
                        : "修改已保留在「待同步修改」中，可以打开草稿修改后重试。"))
                .setNegativeButton("稍后", null)
                .setNeutralButton("修改草稿", (view, which) -> {
                    failedEventOperation = id;
                    eventScreen.showDraft(draft, "create".equals(command.optString("action"))
                            ? null : command.optString("event_id"), command.optJSONObject("base_event"));
                    showEventScreen();
                });
        dialog.show();
    }

    private void changePending(String id, boolean discard, boolean confirmOverlap) {
        submit(executor, () -> {
            try {
                JSONObject base = currentSnapshot;
                if (base == null) return;
                JSONObject next = new JSONObject(base.toString());
                JSONArray queue = NativeOutbox.operations(next);
                for (int i = 0; i < queue.length(); i++) {
                    JSONObject op = queue.getJSONObject(i);
                    if (!id.equals(op.getString("id"))) continue;
                    if (discard) queue.remove(i);
                    else {
                        if (confirmOverlap) {
                            JSONObject command = op.getJSONObject("command");
                            String newId = java.util.UUID.randomUUID().toString();
                            if ("create".equals(command.optString("action")) && command.getJSONObject("event").isNull("source_idea_id"))
                                command.put("event_id", deterministicId("calendar:" + next.getString("user_id") + ":" + newId));
                            op.put("id", newId);
                            command.put("confirm_overlap", true);
                        }
                        op.put("state", "pending").put("attempts", 0).put("next_attempt", 0).remove("error");
                    }
                    NativeOutbox.project(next);
                    persistNative(next);
                    refreshSyncPanel();
                    pushNativeChanges();
                    break;
                }
            } catch (Exception error) {
                runOnUiThread(() -> Toast.makeText(this, "无法更新本机修改", Toast.LENGTH_SHORT).show());
            }
        });
    }

    private final android.net.ConnectivityManager.NetworkCallback networkCallback = new android.net.ConnectivityManager.NetworkCallback() {
        @Override public void onAvailable(android.net.Network network) {
            syncHandler.post(() -> {
                if (!isDestroyed()) {
                    resumePendingNow.set(true);
                    syncSnapshot(true);
                    flushBaguFavorites();
                }
            });
        }
        @Override public void onLost(android.net.Network network) {
            syncHandler.post(() -> {
                if (!isDestroyed()) {administrator = false; workspace.closeAdmin();}
            });
        }
    };

    @Override protected void onStart() {
        super.onStart();
        if (appUpdate != null) appUpdate.check(false);
        getSystemService(android.net.ConnectivityManager.class).registerDefaultNetworkCallback(networkCallback);
    }

    @Override protected void onPause() {
        calendarForeground = false;
        calendarEvents.stop();
        if (experienceHub != null) experienceHub.flushDraft();
        if (appUpdate != null) appUpdate.setForeground(false);
        if (addVoiceButton != null) addVoiceButton.cancelGesture();
        if (voiceCapture != null && voiceCapture.isActive()) {
            cancelVoiceInput();
            navigation.setVisibility(View.VISIBLE);
        }
        super.onPause();
    }

    @Override protected void onStop() {
        getSystemService(android.net.ConnectivityManager.class).unregisterNetworkCallback(networkCallback);
        super.onStop();
    }

    private void showIdeas(boolean abandoned) {
        JSONObject snapshot = currentSnapshot;
        if (snapshot == null) return;
        JSONArray ideas = snapshot.optJSONArray("ideas");
        java.util.List<JSONObject> items = new java.util.ArrayList<>();
        java.util.List<String> labels = new java.util.ArrayList<>();
        if (ideas != null) for (int i = ideas.length() - 1; i >= 0; i--) {
            JSONObject item = ideas.optJSONObject(i);
            if (item == null || abandoned != "abandoned".equals(item.optString("status"))) continue;
            items.add(item);
            String linked = linkedEvent(snapshot, item);
            labels.add(item.optString("title") + (!linked.isEmpty() ? " · 已创建日程" :
                    item.optBoolean("awaiting_sync") ? " · 待同步" : ""));
        }
        AlertDialog.Builder dialog = new AlertDialog.Builder(this).setTitle((abandoned ? "已放弃" : "待安排") + " · " + items.size())
                .setNeutralButton(abandoned ? "返回待安排" : "已放弃", (view, button) -> showIdeas(!abandoned))
                .setNegativeButton("关闭", null);
        if (!items.isEmpty()) dialog.setItems(labels.toArray(new String[0]), (view, index) -> ideaActions(items.get(index), abandoned));
        if (!abandoned) dialog.setPositiveButton("记录想法", (view, button) -> editIdea(null));
        dialog.show();
    }

    private void ideaActions(JSONObject idea, boolean abandoned) {
        AlertDialog.Builder dialog = new AlertDialog.Builder(this).setTitle(idea.optString("title")).setNegativeButton("返回", (view, button) -> showIdeas(abandoned));
        if (abandoned) {dialog.setMessage(idea.optString("note")).show(); return;}
        String linked = linkedEvent(currentSnapshot, idea);
        boolean alreadyArranged = !linked.isEmpty();
        dialog.setItems(new String[]{alreadyArranged ? "查看关联日程" : "正式安排时间", "修改想法", "放弃"}, (view, index) -> {
            if (index == 0) {
                if (alreadyArranged) showEventFromSnapshot(linked);
                else {failedEventOperation = null; eventScreen.arrangeIdea(idea); showEventScreen();}
            } else if (index == 1) editIdea(idea);
            else submitIdea("abandon", idea);
        }).show();
    }

    private String linkedEvent(JSONObject snapshot, JSONObject idea) {
        if (snapshot == null) return "";
        String linked = NativeWorkspace.value(idea, "arranged_event_id");
        try {
            if (linked.isEmpty()) linked = deterministicId("idea:" + snapshot.getString("user_id") + ":" + idea.getString("id"));
            for (JSONObject event : NativeWorkspace.rows(snapshot, "events"))
                if (linked.equals(event.optString("id"))) return linked;
        } catch (Exception ignored) {}
        return "";
    }

    private void editIdea(JSONObject original) {
        LinearLayout fields = new LinearLayout(this);
        fields.setOrientation(LinearLayout.VERTICAL);
        fields.setPadding(dp(20), dp(8), dp(20), 0);
        EditText title = new EditText(this), note = new EditText(this), links = new EditText(this);
        title.setHint("标题"); title.setSingleLine(true);
        note.setHint("备注");
        links.setHint("参考链接，每行一条");
        if (original != null) {
            title.setText(original.optString("title")); note.setText(original.optString("note"));
            StringBuilder text = new StringBuilder();
            JSONArray existing = original.optJSONArray("reference_links");
            if (existing != null) for (int i = 0; i < existing.length(); i++) {
                JSONObject link = existing.optJSONObject(i);
                if (link == null) continue;
                if (!link.optString("title").isEmpty()) text.append(link.optString("title")).append(" | ");
                text.append(link.optString("url")).append("\n");
            }
            links.setText(text.toString());
        }
        fields.addView(title); fields.addView(note); fields.addView(links);
        AlertDialog dialog = new AlertDialog.Builder(this).setTitle(original == null ? "记录想法" : "修改想法")
                .setView(fields).setNegativeButton("取消", null).setPositiveButton("保存", null).create();
        dialog.setOnShowListener(v -> dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(button -> {
            String name = title.getText().toString().trim();
            if (name.isEmpty() || name.length() > 200) {title.setError("标题须为 1 至 200 个字符"); return;}
            try {
                JSONArray references = new JSONArray();
                for (String row : links.getText().toString().split("\n")) {
                    if (row.trim().isEmpty()) continue;
                    String[] parts = row.split("\\|", 2);
                    String url = parts[parts.length - 1].trim();
                    String scheme = Uri.parse(url).getScheme();
                    if ((! "https".equals(scheme) && ! "http".equals(scheme)) || references.length() >= 20) {
                        links.setError("最多 20 条 HTTP 或 HTTPS 链接"); return;
                    }
                    references.put(new JSONObject().put("title", parts.length == 2 ? parts[0].trim() : "").put("url", url));
                }
                JSONObject item = new JSONObject().put("title", name).put("note", note.getText().toString())
                        .put("reference_links", references);
                if (original != null) item.put("id", original.getString("id"));
                submitIdea(original == null ? "create" : "edit", item);
                dialog.dismiss();
            } catch (Exception error) {title.setError("无法保存事项");}
        }));
        dialog.show();
    }

    private void submitIdea(String action, JSONObject item) {
        try {
            String owner = currentSnapshot.getString("user_id");
            String operation = java.util.UUID.randomUUID().toString();
            String id = "create".equals(action) ? deterministicId("idea-create:" + owner + ":" + operation) : item.getString("id");
            JSONObject command = new JSONObject().put("idea_id", id).put("action", action);
            if (!"abandon".equals(action))
                for (String key : new String[]{"title", "note", "reference_links"}) command.put(key, item.get(key));
            enqueueNative(owner, operation, "ideas", command, () -> showIdeas(false));
        } catch (Exception error) {Toast.makeText(this, "无法保存事项", Toast.LENGTH_SHORT).show();}
    }

    private static String readResponse(InputStream input) throws Exception {
        if (input == null) return "";
        try (InputStream stream = input; ByteArrayOutputStream buffer = new ByteArrayOutputStream()) {
            copy(stream, buffer);
            return buffer.toString(StandardCharsets.UTF_8.name());
        }
    }

    private void promptCreateTodo(LocalDate date) {
        EditText title = new EditText(this);
        title.setSingleLine(true);
        title.setHint("例如：准备面试问题");
        title.setPadding(dp(22), dp(10), dp(22), dp(10));
        new AlertDialog.Builder(this).setTitle("新建待办 · " + date)
                .setView(title)
                .setNegativeButton("取消", null)
                .setPositiveButton("保存", (dialog, which) -> {
                    String value = title.getText().toString().trim();
                    if (value.isEmpty()) {
                        Toast.makeText(this, "请输入待办内容", Toast.LENGTH_SHORT).show();
                        return;
                    }
                    writeTodo("create", null, value, date, false);
                }).show();
    }

    private void writeTodo(String action, String id, String title, LocalDate date, boolean completed) {
        if (currentSnapshot == null) return;
        try {
            String owner = currentSnapshot.getString("user_id");
            String operation = java.util.UUID.randomUUID().toString();
            JSONObject command = new JSONObject().put("action", action)
                    .put("todo_id", id == null ? deterministicId("todo:" + owner + ":" + operation) : id);
            if (action.equals("create")) command.put("title", title).put("due_date", date.toString());
            if (action.equals("completion")) command.put("completed", completed);
            enqueueNative(owner, operation, "todos", command,
                    () -> Toast.makeText(this, "待办已保存到本机", Toast.LENGTH_SHORT).show());
        } catch (Exception error) {
            Toast.makeText(this, "无法保存待办", Toast.LENGTH_LONG).show();
        }
    }

    private String uploadCompletionImage(android.net.Uri uri, String owner) throws Exception {
        String cookie = CookieManager.getInstance().getCookie(ORIGIN);
        String csrf = cookie == null ? null : currentCsrf(cookie);
        if (owner.isEmpty() || csrf == null || !owner.equals(sessionOwner)) return null;
        String mime = getContentResolver().getType(uri);
        if (mime == null || !mime.startsWith("image/")) return null;
        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        try (InputStream input = getContentResolver().openInputStream(uri)) {
            if (input == null) return null;
            byte[] block = new byte[16384];
            for (int n; (n = input.read(block)) != -1;) {
                if (bytes.size() + n > 8 * 1024 * 1024) return null;
                bytes.write(block, 0, n);
            }
        }
        if (!cookie.equals(CookieManager.getInstance().getCookie(ORIGIN))) return null;
        HttpURLConnection connection = (HttpURLConnection) new URL(ORIGIN + "/my-schedule/note-images").openConnection();
        try {
            connection.setConnectTimeout(8000);
            connection.setReadTimeout(20000);
            connection.setInstanceFollowRedirects(false);
            connection.setRequestMethod("POST");
            connection.setRequestProperty("Content-Type", mime);
            connection.setRequestProperty("Cookie", cookie);
            connection.setRequestProperty("X-CSRF-Token", csrf);
            connection.setRequestProperty("X-Awesome-Client", "android");
            connection.setDoOutput(true);
            connection.setFixedLengthStreamingMode(bytes.size());
            try (OutputStream output = connection.getOutputStream()) { bytes.writeTo(output); }
            if (connection.getResponseCode() != 201) return null;
            try (InputStream input = connection.getInputStream()) {
                String path = new JSONObject(readResponse(input)).getString("url");
                if (!path.matches("/my-schedule/note-images/[0-9a-f]{64}[.](png|jpeg|gif|webp)")) return null;
                return "![备注图片](" + path + ")";
            }
        } finally { connection.disconnect(); }
    }

    private String currentCsrf(String cookie) throws Exception {
        return currentCsrf(cookie, 8000, null);
    }

    private String currentCsrf(String cookie, int timeout, String trace) throws Exception {
        if (sessionCsrf != null && cookie.equals(sessionCookie)) return sessionCsrf;
        long started = SystemClock.elapsedRealtime();
        int status = 0;
        HttpURLConnection connection = (HttpURLConnection) new URL(ORIGIN + "/api/mobile/v1/session").openConnection();
        try {
            connection.setRequestProperty("Cookie", cookie);
            connection.setRequestProperty("X-Awesome-Client", "android");
            if (trace != null) NativePerformance.attachTrace(connection, trace);
            connection.setConnectTimeout(timeout);
            connection.setReadTimeout(timeout);
            connection.setInstanceFollowRedirects(false);
            status = connection.getResponseCode();
            if (status != 200) return null;
            ByteArrayOutputStream buffer = new ByteArrayOutputStream();
            try (InputStream input = connection.getInputStream()) { copy(input, buffer); }
            JSONObject session = new JSONObject(buffer.toString(StandardCharsets.UTF_8.name()));
            if (!cookie.equals(CookieManager.getInstance().getCookie(ORIGIN)) ||
                    currentSnapshot != null && !session.getString("user_id").equals(currentSnapshot.optString("user_id")))
                return null;
            String token = session.getString("csrf_token");
            sessionCsrf = null;
            sessionCookie = cookie;
            sessionOwner = session.getString("user_id");
            sessionCsrf = token;
            return token;
        } finally {
            connection.disconnect();
            if (trace != null) performance.record("mobile", "request", started, status, trace);
            if (cookie.equals(sessionCookie)) performance.flush(cookie, sessionCsrf);
        }
    }

    private void syncSnapshot(boolean force) {
        if (isDestroyed()) return;
        if (acceptanceHoldSync) return;
        long now = System.currentTimeMillis();
        if (!force && now - lastSyncAttempt < 30_000 &&
                (currentSnapshot == null || currentSnapshot.optJSONArray("outbox") == null ||
                currentSnapshot.optJSONArray("outbox").length() == 0)) return;
        String cookie = CookieManager.getInstance().getCookie(ORIGIN);
        if (!hasSessionCookie(cookie)) return;
        if (!snapshotSyncQueued.compareAndSet(false, true)) {
            if (force) snapshotRefreshPending.set(true);
            return;
        }
        lastSyncAttempt = now;
        executor.execute(() -> {
            HttpURLConnection connection = null;
            long started = android.os.SystemClock.elapsedRealtime();
            int metricStatus = 0;
            String trace = NativePerformance.traceId();
            String node = "mobile";
            CalendarRevision revision = null;
            try {
                if (currentSnapshot == null && OfflineStore.prefs(this).contains("user_id")) {
                    JSONObject session = readNativeJson("/api/mobile/v1/session", cookie, trace);
                    if (!cookie.equals(CookieManager.getInstance().getCookie(ORIGIN))) return;
                    try {
                        JSONObject cached = OfflineStore.load(this);
                        if (session.getString("user_id").equals(cached.optString("user_id"))) {
                            currentSnapshot = cached;
                            runOnUiThread(() -> {if (currentSnapshot == cached) dashboard.setSnapshot(cached);});
                        } else if (cached.optJSONArray("outbox") != null && cached.getJSONArray("outbox").length() > 0) {
                            // Keep the previous account's commands locked until the user chooses how to proceed.
                            runOnUiThread(() -> {
                                if (isFinishing() || isDestroyed()) return;
                                new AlertDialog.Builder(this).setTitle("上一个账号仍有未同步修改")
                                    .setNegativeButton("切换回原账号", (view, button) -> showNativeAuth("login"))
                                    .setPositiveButton("清除旧缓存", (view, button) -> submit(executor, () -> {
                                        try {
                                            ReminderScheduler.cancelAll(this);
                                            OfflineStore.clear(this);
                                        } catch (RuntimeException error) {
                                            android.util.Log.w("MainActivity", "Could not clear the local cache", error);
                                        }
                                        syncSnapshot(true);
                                    })).show();
                            });
                            return;
                        }
                    } catch (Exception ignored) { /* A damaged cache can be replaced by a verified snapshot. */ }
                }
                if (!flushNative(cookie, trace)) return;
                JSONObject base = currentSnapshot;
                revision = notifiedCalendarRevision;
                if (revision != null && !cookie.equals(revision.cookie())) revision = null;
                boolean full = base == null || fullNativeRefresh.getAndSet(false);
                String resource = full ? "snapshot" : "calendar";
                node = full ? "mobile" : "calendar";
                started = SystemClock.elapsedRealtime();
                connection = (HttpURLConnection) new URL(ORIGIN + "/api/mobile/v1/" + resource).openConnection();
                connection.setRequestProperty("Cookie", cookie);
                connection.setRequestProperty("Accept", "application/json");
                connection.setRequestProperty("X-Awesome-Client", "android");
                NativePerformance.attachTrace(connection, trace);
                connection.setConnectTimeout(8000);
                connection.setReadTimeout(10000);
                connection.setInstanceFollowRedirects(false);
                int status = connection.getResponseCode();
                metricStatus = status;
                if (status == 401 || status == 403 || status == 303) {
                    runOnUiThread(() -> {
                        if (!cookie.equals(CookieManager.getInstance().getCookie(ORIGIN))) return;
                        expireSession();
                    });
                    return;
                }
                if (status != 200) throw new java.io.IOException("日历读取失败");
                String body;
                try (InputStream stream = connection.getInputStream()) {
                    ByteArrayOutputStream buffer = new ByteArrayOutputStream();
                    copy(stream, buffer);
                    body = buffer.toString(StandardCharsets.UTF_8.name());
                }
                JSONObject response = new JSONObject(body);
                if (response.getInt("schema_version") != 1 || !cookie.equals(CookieManager.getInstance().getCookie(ORIGIN))) return;
                boolean changedOwner = !full && !base.getString("user_id").equals(response.getString("user_id"));
                JSONObject snapshot = full || changedOwner ? response : new JSONObject(base.toString());
                if (changedOwner) snapshot.put("experiences", new JSONArray());
                else if (!full) {
                    for (String key : new String[]{"events", "todos", "ideas", "profile"}) snapshot.put(key, response.get(key));
                    snapshot.put("is_admin", response.optBoolean("is_admin"));
                }
                snapshot.remove("confirmed_events");
                snapshot.remove("confirmed_ideas");
                snapshot.remove("confirmed_todos");
                if (base != null && base.optString("user_id").equals(snapshot.optString("user_id"))) {
                    if (full && base.has("experience_cache"))
                        snapshot.put("experience_cache", base.get("experience_cache"));
                    // Retain commands and reapply any writes queued between flushing and taking the base snapshot.
                    JSONArray outbox = base.optJSONArray("outbox");
                    if (outbox != null && outbox.length() > 0) {
                        snapshot.put("outbox", new JSONArray(outbox.toString()));
                        NativeOutbox.project(snapshot);
                    }
                }
                snapshot.put("calendar_server_time", response.getString("server_time"));
                String previousOwner = OfflineStore.prefs(this).getString("user_id", null);
                if (previousOwner != null && !previousOwner.equals(snapshot.getString("user_id"))) {
                    ReminderScheduler.cancelAll(this);
                    sessionCsrf = null;
                }
                synchronized (nativeStateLock) {
                    if (!cookie.equals(CookieManager.getInstance().getCookie(ORIGIN))) return;
                    if (currentSnapshot != base) {
                        if (revision != null) snapshotRefreshPending.set(true);
                        return;
                    }
                    OfflineStore.save(this, snapshot);
                    currentSnapshot = snapshot;
                    // Only a calendar read started after this notification can cover its revision.
                    if (revision != null) appliedCalendarRevision = revision;
                }
                if (full && sessionCsrf == null) {
                    // The optional timing upload waits for a verified session on its own execution path.
                    executor.execute(() -> {try {currentCsrf(cookie);} catch (Exception ignored) {}});
                }
                runOnUiThread(() -> {
                    if (!cookie.equals(CookieManager.getInstance().getCookie(ORIGIN))) return;
                    if (currentSnapshot != snapshot) return;
                    administrator = snapshot.optBoolean("is_admin");
                    if (!administrator) workspace.closeAdmin();
                    offlineUnlockOffered = false;
                    dashboard.setSnapshot(snapshot);
                    dashboard.setReadOnly(false, () -> showNativeAuth("login"));
                    if (offlineVisible) showNative(true);
                    if (experienceHub.getVisibility() == View.VISIBLE)
                        experienceHub.setOwner(snapshot.optString("user_id"));
                    flushBaguFavorites();
                    if (accountScreen != null && accountScreen.view().getVisibility() == View.VISIBLE)
                        accountScreen.refreshSync(currentSnapshot);
                    if (experienceList != null && experienceList.getVisibility() == View.VISIBLE)
                        experienceList.setSnapshot(snapshot);
                    if (pendingEventId != null) {
                        String requested = pendingEventId;
                        pendingEventId = null;
                        activeTab = ADD_TAB;
                        updateNavigation();
                        showEventFromSnapshot(requested);
                    }
                });
                int count = ReminderScheduler.reschedule(this, snapshot);
                if (count > 0 && Build.VERSION.SDK_INT >= 33 &&
                        checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
                    runOnUiThread(() -> requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, NOTICE_REQUEST));
                }
                if (count > 0 && Build.VERSION.SDK_INT >= 31) {
                    AlarmManager alarms = (AlarmManager) getSystemService(ALARM_SERVICE);
                    if (!alarms.canScheduleExactAlarms() &&
                            !OfflineStore.prefs(this).getBoolean("exact_prompted", false)) {
                        OfflineStore.prefs(this).edit().putBoolean("exact_prompted", true).apply();
                        runOnUiThread(() -> {
                            if (isFinishing() || isDestroyed()) return;
                            new AlertDialog.Builder(this)
                                .setTitle("提醒可能延迟")
                                .setMessage("系统尚未允许精确提醒。当前已设置普通系统提醒，触发时间可能延迟。")
                                .setNegativeButton("稍后", null)
                                .setPositiveButton("打开设置", (dialog, which) -> {
                                    try {
                                        startActivity(new Intent(Settings.ACTION_REQUEST_SCHEDULE_EXACT_ALARM,
                                                Uri.parse("package:" + getPackageName())));
                                    } catch (Exception ignored) {
                                        Toast.makeText(this, "请在系统设置中允许精确提醒", Toast.LENGTH_LONG).show();
                                    }
                                }).show();
                        });
                    }
                }
            } catch (NativeSessionExpired error) {
                runOnUiThread(() -> {
                    if (!cookie.equals(CookieManager.getInstance().getCookie(ORIGIN))) return;
                    expireSession();
                });
            } catch (Exception ignored) {
                runOnUiThread(() -> {
                    if (currentSnapshot == null && OfflineStore.prefs(this).contains("user_id") && !offlineUnlockOffered) {
                        offlineUnlockOffered = true;
                        offerOffline();
                    } else if (currentSnapshot == null && !OfflineStore.prefs(this).contains("user_id")) {
                        showOfflineMessage("无法连接服务器，本机暂无可用缓存。");
                    } else if (!offlineUnlockOffered) {
                        // The cached snapshot is already on screen; state the offline/session mode once.
                        offlineUnlockOffered = true;
                        boolean signedIn = hasSessionCookie(CookieManager.getInstance().getCookie(ORIGIN));
                        if (!signedIn) dashboard.setReadOnly(true, () -> showNativeAuth("login"));
                        String message = OfflineSavePolicy.offlineMessage(signedIn);
                        if (BuildConfig.DEBUG) android.util.Log.i("OfflineState",
                                (signedIn ? "queueable: " : "read-only: ") + message + " (cached view)");
                        Toast.makeText(this, message, Toast.LENGTH_LONG).show();
                    }
                });
            } finally {
                if (connection != null) connection.disconnect();
                if (connection != null) performance.record(node, "request", started, metricStatus, trace);
                if (cookie.equals(sessionCookie)) performance.flush(cookie, sessionCsrf);
                snapshotSyncQueued.set(false);
                if (snapshotRefreshPending.getAndSet(false)) syncSnapshot(true);
                else if (revision != null && calendarRefreshPending(revision)) {
                    CalendarRevision failedRevision = revision;
                    runOnUiThread(() -> retryCalendarRefresh(failedRevision));
                }
            }
        });
    }

    private void nativeLogout() {
        executor.execute(() -> {
            try {
                String cookie = CookieManager.getInstance().getCookie(ORIGIN);
                String token = cookie == null ? null : currentCsrf(cookie);
                authForm("/auth/logout", "csrf_token=" + formValue(token == null ? "" : token));
                signOutLocal();
                syncHandler.postDelayed(() -> selectTab(CALENDAR_TAB), 120);
            } catch (Exception error) {
                runOnUiThread(() -> Toast.makeText(this, "暂时无法退出，请检查网络后重试", Toast.LENGTH_LONG).show());
            }
        });
    }

    private void confirmLogout() {
        JSONObject snapshot = currentSnapshot;
        JSONArray operations = snapshot == null ? null : snapshot.optJSONArray("outbox");
        int outbox = operations == null ? 0 : operations.length();
        String owner = syncOwner(snapshot);
        int bagu = owner.isEmpty() ? 0 : NativeBaguStore.pendingCount(this, owner);
        int count = outbox + bagu;
        new AlertDialog.Builder(this).setTitle("退出登录？")
                .setMessage(count == 0 ? "退出会清除本机缓存与八股收藏缓存。"
                        : "还有 " + count + " 条本机修改（日程/待办 " + outbox + " 条、八股收藏 " + bagu
                        + " 条）。退出会舍弃这些修改并清除缓存。")
                .setNegativeButton("取消", null)
                .setPositiveButton("退出", (confirmation, button) -> nativeLogout()).show();
    }

    /** An expired cookie keeps the local snapshot readable; only the session state is dropped. */
    private void expireSession() {
        if (isFinishing() || isDestroyed()) return;
        clearSessionState();
        if (OfflineStore.hasData(this)) {
            // Expired means read-only: displayOffline(false) never promises an automatic sync.
            displayOffline(false);
            return;
        }
        syncHandler.postDelayed(this::showLoggedOutAccount, 120);
        Toast.makeText(this, "登录已过期，请重新登录", Toast.LENGTH_LONG).show();
    }

    private void showLoggedOutAccount() {
        cancelVoiceInput();
        activeTab = ACCOUNT_TAB;
        updateNavigation();
        showAccountScreen();
    }

    /** A user-initiated sign-out also discards the local cache. */
    private void signOutLocal() {
        clearSessionState();
        clearLocalData();
    }

    /** Drops the session, the in-memory snapshot and the cookies, but keeps the local cache. */
    private void clearSessionState() {
        stopBackgroundSync();
        syncHandler.removeCallbacks(retryNative);
        syncHandler.removeCallbacks(retryBaguFavorites);
        runOnUiThread(() -> {
            calendarEvents.stop();
            notifiedCalendarRevision = null;
            appliedCalendarRevision = null;
            retriedCalendarRevision = null;
            clearAccountDisplay();
            CookieManager.getInstance().removeAllCookies(null);
            CookieManager.getInstance().flush();
        });
    }

    private void clearLocalData() {
        submit(executor, () -> {
            try {
                ReminderScheduler.cancelAll(this);
                OfflineStore.clear(this);
            } catch (RuntimeException error) {
                android.util.Log.w("MainActivity", "Could not clear the local cache", error);
            }
        });
    }

    private void clearAccountDisplay() {
        if (experienceHub != null) experienceHub.setOwner("");
        hideExperienceHub();
        workspaceGeneration++;
        workspaceBusy = false;
        workspace.close();
        resume.close();
        performance.clear();
        administrator = false;
        experienceGeneration++;
        exportGeneration++;
        exportExperienceId = null;
        exportScreen.close();
        synchronized (nativeStateLock) {currentSnapshot = null;}
        sessionCsrf = null;
        sessionCookie = null;
        sessionOwner = null;
        clearPendingSave();
        if (dashboard != null) dashboard.setReadOnly(false, () -> showNativeAuth("login"));
        dashboard.setSnapshot(null);
        dashboard.setVisibility(View.GONE);
        eventScreen.setVisibility(View.GONE);
        exportScreen.setVisibility(View.GONE);
        experienceList.setSnapshot(null);
        experienceList.setVisibility(View.GONE);
        if (accountScreen != null) accountScreen.view().setVisibility(View.GONE);
        navigation.setVisibility(View.GONE);
        if (authScreen != null) authScreen.close();
        if (voiceFab != null) voiceFab.setVisibility(View.GONE);
    }

    /** Offline content is readable without any device-credential prompt. */
    private void offerOffline() {
        runOnUiThread(this::displayOffline);
    }

    /** Offline entry that derives queueability from the current session. */
    private void displayOffline() {
        displayOffline(hasSessionCookie(CookieManager.getInstance().getCookie(ORIGIN)));
    }

    /**
     * @param canQueue true only when a valid session still exists, so edits may be queued for later
     *                 sync; false when the session expired and cached data is read-only until login.
     */
    private void displayOffline(boolean canQueue) {
        try {
            JSONObject snapshot = OfflineStore.load(this);
            currentSnapshot = snapshot;
            dashboard.setSnapshot(snapshot);
            dashboard.setReadOnly(!canQueue, () -> showNativeAuth("login"));
            showNative(true);
            String message = OfflineSavePolicy.offlineMessage(canQueue);
            if (BuildConfig.DEBUG)
                android.util.Log.i("OfflineState", (canQueue ? "queueable: " : "read-only: ") + message);
            offlineUnlockOffered = true;
            Toast.makeText(this, message, Toast.LENGTH_LONG).show();
        } catch (Exception error) {
            dashboard.setReadOnly(false, () -> showNativeAuth("login"));
            showOfflineMessage("无法连接服务器，且本机暂无可用的离线内容。");
        }
    }

    private void showOfflineMessage(String message) {
        hideExperienceHub();
        offlineVisible = true;
        dashboard.setVisibility(View.GONE);
        eventScreen.setVisibility(View.GONE);
        exportScreen.setVisibility(View.GONE);
        offline.setVisibility(View.VISIBLE);
        offline.setText(message);
        retry.setVisibility(View.VISIBLE);
        navigation.setVisibility(View.GONE);
        if (accountScreen != null) accountScreen.view().setVisibility(View.GONE);
        if (voiceEntry != null) voiceEntry.setVisibility(View.GONE);
        cancelVoiceInput();
        tintStatusBar(Color.WHITE);
        updateVoiceFab();
    }

    private void retryConnection() {
        if (hasSessionCookie(CookieManager.getInstance().getCookie(ORIGIN))) {
            offlineUnlockOffered = false;
            syncSnapshot(true);
        } else if (OfflineStore.hasData(this)) displayOffline(false);
        else showLoggedOutAccount();
    }

    private void showNativeExport(String id) {
        hideExperienceHub();
        experienceList.setVisibility(View.GONE);
        if (accountScreen != null) accountScreen.view().setVisibility(View.GONE);
        if (voiceEntry != null) voiceEntry.setVisibility(View.GONE);
        exportExperienceId = id;
        activeTab = EXPERIENCES_TAB;
        updateNavigation();
        dashboard.setVisibility(View.GONE);
        eventScreen.setVisibility(View.GONE);
        exportScreen.setVisibility(View.VISIBLE);
        navigation.setVisibility(View.VISIBLE);
        loadExportPdf();
        tintStatusBar(Color.WHITE);
        updateVoiceFab();
    }

    private void leaveExport() {
        exportGeneration++;
        exportExperienceId = null;
        exportScreen.close();
        showExperienceList();
    }

    private void shareNativeMarkdown(String id, String title) {
        String cookie = CookieManager.getInstance().getCookie(ORIGIN);
        if (!hasSessionCookie(cookie)) {showLoggedOutAccount(); return;}
        executor.execute(() -> {
            HttpURLConnection connection = null;
            try {
                String path = NativeWorkspace.EXPERIENCES + "/" + Uri.encode(id) + "/export.md";
                connection = (HttpURLConnection) new URL(ORIGIN + path).openConnection();
                connection.setRequestProperty("Cookie", cookie);
                connection.setRequestProperty("X-Awesome-Client", "android");
                connection.setConnectTimeout(8000);
                connection.setReadTimeout(15000);
                connection.setInstanceFollowRedirects(false);
                if (connection.getResponseCode() != 200) throw new java.io.IOException("导出失败");
                String content = readResponse(connection.getInputStream());
                if (content.length() > 250_000) throw new java.io.IOException("内容过长，请保存为 Markdown 文件");
                runOnUiThread(() -> {
                    if (!cookie.equals(CookieManager.getInstance().getCookie(ORIGIN)) || isFinishing()) return;
                    startActivity(Intent.createChooser(new Intent(Intent.ACTION_SEND).setType("text/plain")
                            .putExtra(Intent.EXTRA_SUBJECT, title).putExtra(Intent.EXTRA_TEXT, content), "分享面经"));
                });
            } catch (Exception error) {
                runOnUiThread(() -> Toast.makeText(this, "无法分享，可重试或保存 Markdown 文件", Toast.LENGTH_LONG).show());
            } finally {if (connection != null) connection.disconnect();}
        });
    }

    private void showAccountScreen() {
        hideGlmNotice();
        clearPendingSave();
        hideExperienceHub();
        if (experienceList != null) experienceList.setVisibility(View.GONE);
        offlineVisible = false;
        offline.setVisibility(View.GONE);
        retry.setVisibility(View.GONE);
        dashboard.setVisibility(View.GONE);
        eventScreen.setVisibility(View.GONE);
        exportScreen.setVisibility(View.GONE);
        accountScreen.show(currentSnapshot,
                hasSessionCookie(CookieManager.getInstance().getCookie(ORIGIN)));
        accountScreen.view().setVisibility(View.VISIBLE);
        navigation.setVisibility(View.VISIBLE);
        activeTab = ACCOUNT_TAB;
        updateNavigation();
        if (voiceEntry != null) voiceEntry.setVisibility(View.GONE);
        tintStatusBar(Color.rgb(245, 250, 250));
        updateVoiceFab();
    }

    private void showModelSettings() {
        workspaceRequest("GET", "/my-schedule/resume/assistant/models", null, data -> {
            JSONArray models = data.optJSONArray("models");
            java.util.ArrayList<JSONObject> rows = new java.util.ArrayList<>();
            java.util.ArrayList<String> labels = new java.util.ArrayList<>();
            for (int i = 0; models != null && i < models.length(); i++) {
                JSONObject model = models.optJSONObject(i);
                if (model == null) continue;
                rows.add(model);
                labels.add((model.optBoolean("is_default") ? "默认 · " : "") +
                        model.optString("name", model.optString("id")) +
                        " · " + model.optString("model"));
            }
            AlertDialog.Builder builder = new AlertDialog.Builder(this)
                    .setTitle("模型配置")
                    .setNegativeButton("关闭", null)
                    .setNeutralButton("添加模型", (dialog, which) -> promptAddModel());
            if (labels.isEmpty()) builder.setMessage("尚未配置简历助手模型。");
            else builder.setItems(labels.toArray(new String[0]), (dialog, which) -> {
                JSONObject model = rows.get(which);
                if (model.optBoolean("is_default") || "default".equals(model.optString("id"))) {
                    Toast.makeText(this, "服务端默认模型由管理员配置，不能在这里删除", Toast.LENGTH_SHORT).show();
                    return;
                }
                new AlertDialog.Builder(this).setTitle("删除模型？")
                        .setMessage(model.optString("name", model.optString("id")))
                        .setNegativeButton("取消", null)
                        .setPositiveButton("删除", (confirm, button) -> workspaceRequest("DELETE",
                                "/my-schedule/resume/assistant/models/" + Uri.encode(model.optString("id")), null,
                                ignored -> {
                                    Toast.makeText(this, "模型已删除", Toast.LENGTH_SHORT).show();
                                    showModelSettings();
                                })).show();
            });
            builder.show();
        });
    }

    private void promptAddModel() {
        LinearLayout form = new LinearLayout(this);
        form.setOrientation(LinearLayout.VERTICAL);
        form.setPadding(dp(20), dp(4), dp(20), 0);
        EditText name = accountField(form, "名称", "例如：我的 GPT");
        EditText base = accountField(form, "API 地址", "https://api.openai.com/v1");
        EditText model = accountField(form, "模型名", "gpt-4o-mini");
        EditText key = accountField(form, "API Key", "");
        key.setInputType(android.text.InputType.TYPE_CLASS_TEXT
                | android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD);
        new AlertDialog.Builder(this).setTitle("添加模型").setView(form)
                .setNegativeButton("取消", null)
                .setPositiveButton("保存", (dialog, which) -> {
                    try {
                        JSONObject body = new JSONObject()
                                .put("name", name.getText().toString().trim())
                                .put("base_url", base.getText().toString().trim())
                                .put("model", model.getText().toString().trim())
                                .put("api_key", key.getText().toString().trim());
                        workspaceRequest("POST", "/my-schedule/resume/assistant/models", body, ignored -> {
                            Toast.makeText(this, "模型已保存", Toast.LENGTH_SHORT).show();
                            showModelSettings();
                        });
                    } catch (org.json.JSONException error) {
                        Toast.makeText(this, "请检查填写内容", Toast.LENGTH_SHORT).show();
                    }
                }).show();
    }

    private EditText accountField(LinearLayout parent, String label, String hint) {
        TextView caption = new TextView(this);
        caption.setText(label);
        caption.setTextColor(Color.rgb(37, 55, 77));
        caption.setTextSize(13);
        caption.setPadding(0, dp(10), 0, dp(4));
        parent.addView(caption);
        EditText field = new EditText(this);
        field.setSingleLine(true);
        field.setHint(hint);
        field.setTextSize(15);
        parent.addView(field, new LinearLayout.LayoutParams(-1, -2));
        return field;
    }

    private void confirmClearCache() {
        JSONObject snapshot = currentSnapshot;
        int outbox = snapshot == null || snapshot.optJSONArray("outbox") == null
                ? 0 : snapshot.optJSONArray("outbox").length();
        String owner = syncOwner(snapshot);
        int bagu = owner.isEmpty() ? 0 : NativeBaguStore.pendingCount(this, owner);
        String message = "会清除本地日历、面经、八股缓存、简历和导出临时文件，不会退出登录，也不会删除个人 GLM Key。"
                + (outbox + bagu > 0 ? "\n\n还有 " + (outbox + bagu) + " 条待同步修改（日程/待办 " + outbox
                + " 条、八股收藏 " + bagu + " 条），清空会一并丢弃。" : "");
        new AlertDialog.Builder(this).setTitle("清空本机缓存？")
                .setMessage(message)
                .setNegativeButton("取消", null)
                .setPositiveButton("清空", (dialog, which) -> clearLocalCache()).show();
    }

    private void clearLocalCache() {
        executor.execute(() -> {
            try {
                ReminderScheduler.cancelAll(this);
                OfflineStore.clear(this);
                deleteTree(getCacheDir());
                performance.clear();
                runOnUiThread(() -> {
                    synchronized (nativeStateLock) {
                        currentSnapshot = null;
                    }
                    dashboard.setSnapshot(null);
                    experienceList.setSnapshot(null);
                    showNative(false);
                    syncSnapshot(true);
                    Toast.makeText(this, "本机缓存已清空", Toast.LENGTH_SHORT).show();
                });
            } catch (Exception error) {
                runOnUiThread(() -> Toast.makeText(this, "清空缓存失败：" + error.getMessage(),
                        Toast.LENGTH_LONG).show());
            }
        });
    }

    private static void deleteTree(java.io.File target) {
        if (target == null || !target.exists()) return;
        java.io.File[] children = target.listFiles();
        if (children != null) for (java.io.File child : children) deleteTree(child);
        target.delete();
    }

    private void showExperienceList() {
        clearPendingSave();
        showNative(false);
        if (accountScreen != null) accountScreen.view().setVisibility(View.GONE);
        if (voiceEntry != null) voiceEntry.setVisibility(View.GONE);
        dashboard.setVisibility(View.GONE);
        experienceList.setSnapshot(currentSnapshot);
        experienceList.setVisibility(View.VISIBLE);
        activeTab = EXPERIENCES_TAB;
        updateNavigation();
    }

    private void showExperienceHub() {
        hideGlmNotice();
        clearPendingSave();
        offlineVisible = false;
        offline.setVisibility(View.GONE);
        retry.setVisibility(View.GONE);
        experienceList.setVisibility(View.GONE);
        accountScreen.view().setVisibility(View.GONE);
        eventScreen.setVisibility(View.GONE);
        exportScreen.setVisibility(View.GONE);
        dashboard.setVisibility(View.GONE);
        if (voiceEntry != null) voiceEntry.setVisibility(View.GONE);
        cancelVoiceInput();
        navigation.setVisibility(View.VISIBLE);
        experienceHub.setVisibility(View.VISIBLE);
        experienceHub.setOwner(NativeWorkspace.value(currentSnapshot, "user_id"));
        experienceHub.openPlaza();
        activeTab = EXPERIENCES_TAB;
        updateNavigation();
        tintStatusBar(Color.WHITE);
        updateVoiceFab();
    }

    private void hideExperienceHub() {
        if (experienceHub == null || experienceHub.getVisibility() != View.VISIBLE) return;
        experienceHub.leave();
        experienceHub.setVisibility(View.GONE);
    }

    private void loadPlazaPage(String path, java.util.function.Consumer<JSONObject> success,
                               java.util.function.Consumer<String> failure) {
        String cookie = CookieManager.getInstance().getCookie(ORIGIN);
        if (!hasSessionCookie(cookie)) { failure.accept("登录后可浏览面经广场"); return; }
        executor.execute(() -> {
            try {
                JSONObject page = readNativeJson(path, cookie);
                runOnUiThread(() -> {
                    if (cookie.equals(CookieManager.getInstance().getCookie(ORIGIN))) success.accept(page);
                    else failure.accept("登录状态已变更");
                });
            } catch (NativeSessionExpired error) {
                runOnUiThread(() -> failure.accept("登录已过期，请重新登录"));
            } catch (Exception error) {
                runOnUiThread(() -> failure.accept("暂时无法加载"));
            }
        });
    }

    private void loadBaguPage(String path, NativeBaguStore.PageRequest request,
                              java.util.function.Consumer<NativeBaguStore.PageResult> success,
                              java.util.function.Consumer<String> failure) {
        String cookie = CookieManager.getInstance().getCookie(ORIGIN);
        String owner = request.owner();
        if (!hasSessionCookie(cookie) || owner.isEmpty() || !baguSessionCurrent(cookie, owner)) {
            failure.accept("登录后可更新八股广场");
            return;
        }
        executor.execute(() -> {
            try {
                if (!request.current().getAsBoolean() || !baguSessionCurrent(cookie, owner)) return;
                if (currentCsrf(cookie) == null || !owner.equals(sessionOwner)) {
                    runOnUiThread(() -> failure.accept("登录状态已变更"));
                    return;
                }
                JSONObject page = readNativeJson(path, cookie);
                if (!request.current().getAsBoolean() || !baguSessionCurrent(cookie, owner)) return;
                NativeBaguStore.PageResult cached = NativeBaguStore.cachePage(this, request, page);
                runOnUiThread(() -> {
                    if (baguSessionCurrent(cookie, owner)) success.accept(cached);
                    else failure.accept("登录状态已变更");
                });
            } catch (NativeSessionExpired error) {
                runOnUiThread(() -> failure.accept("登录已过期，请重新登录"));
            } catch (Exception error) {
                runOnUiThread(() -> failure.accept("暂时无法加载"));
            }
        });
    }

    private final Runnable retryBaguFavorites = this::flushBaguFavorites;

    private void saveBaguFavorite(String owner, JSONObject card, boolean marked,
                                  java.util.function.Consumer<Boolean> complete) {
        submit(localWrites, () -> {
            boolean saved = false;
            try {
                if (owner.equals(NativeWorkspace.value(currentSnapshot, "user_id"))) {
                    NativeBaguStore.setFavorite(this, owner, card, marked);
                    OfflineStore.setSyncFlag(this, SyncStatus.baguFailedKey(owner), false);
                    saved = true;
                }
            } catch (Exception ignored) { }
            boolean persisted = saved;
            runOnUiThread(() -> {
                if (isDestroyed()) return;
                complete.accept(persisted);
                if (persisted) {
                    refreshSyncPanel();
                    syncHandler.removeCallbacks(retryBaguFavorites);
                    syncHandler.postDelayed(retryBaguFavorites, 650);
                }
            });
        });
    }

    private boolean baguSessionCurrent(String cookie, String owner) {
        return cookie.equals(CookieManager.getInstance().getCookie(ORIGIN))
                && owner.equals(NativeWorkspace.value(currentSnapshot, "user_id"));
    }

    private void flushBaguFavorites() {
        if (isFinishing() || isDestroyed()) return;
        String cookie = CookieManager.getInstance().getCookie(ORIGIN);
        String owner = NativeWorkspace.value(currentSnapshot, "user_id");
        if (!hasSessionCookie(cookie) || owner.isEmpty()) return;
        if (!baguSyncQueued.compareAndSet(false, true)) {
            baguSyncPending.set(true);
            return;
        }
        executor.execute(() -> {
            boolean changed = false;
            boolean failed = false;
            try {
                JSONArray batch = NativeBaguStore.batch(this, owner);
                if (batch.length() == 0 || !baguSessionCurrent(cookie, owner)) return;
                OfflineStore.setSyncFlag(this, SyncStatus.baguFailedKey(owner), false);
                String csrf = currentCsrf(cookie);
                if (csrf == null || !owner.equals(sessionOwner)) {
                    failed = true;
                    return;
                }
                while (batch.length() > 0 && baguSessionCurrent(cookie, owner)) {
                    JSONObject reply = sendBaguFavorites(cookie, csrf, batch);
                    if (reply == null || !baguSessionCurrent(cookie, owner)) {
                        failed = true;
                        break;
                    }
                    if (!NativeBaguStore.acknowledge(this, owner, batch, reply)) break;
                    changed = true;
                    batch = NativeBaguStore.batch(this, owner);
                }
            } catch (Exception error) {
                // The same target values remain queued for the next reconnect or background check.
                failed = true;
            } finally {
                int remaining = NativeBaguStore.pendingCount(this, owner);
                if (remaining == 0 && changed) {
                    OfflineStore.setSyncFlag(this, SyncStatus.baguConfirmedKey(owner), true);
                    OfflineStore.setSyncFlag(this, SyncStatus.baguFailedKey(owner), false);
                } else if (failed && remaining > 0) {
                    OfflineStore.setSyncFlag(this, SyncStatus.baguFailedKey(owner), true);
                } else if (remaining > 0) {
                    OfflineStore.setSyncFlag(this, SyncStatus.baguFailedKey(owner), false);
                }
                baguSyncQueued.set(false);
                refreshSyncPanel();
                if (changed) runOnUiThread(() -> {
                    if (!isDestroyed() && baguSessionCurrent(cookie, owner)) experienceHub.refreshBaguFavorites(owner);
                });
                if (baguSyncPending.getAndSet(false)) syncHandler.post(retryBaguFavorites);
            }
        });
    }

    private JSONObject sendBaguFavorites(String cookie, String csrf, JSONArray batch) throws Exception {
        HttpURLConnection request = (HttpURLConnection) new URL(
                ORIGIN + NativeWorkspace.API + "/bagu/favorites/sync").openConnection();
        try {
            request.setRequestMethod("POST");
            request.setRequestProperty("Cookie", cookie);
            request.setRequestProperty("X-CSRF-Token", csrf);
            request.setRequestProperty("X-Awesome-Client", "android");
            request.setRequestProperty("Accept", "application/json");
            request.setRequestProperty("Content-Type", "application/json; charset=UTF-8");
            request.setInstanceFollowRedirects(false);
            request.setConnectTimeout(8000);
            request.setReadTimeout(12000);
            request.setDoOutput(true);
            byte[] body = new JSONObject().put("changes", NativeBaguStore.wireBatch(batch)).toString()
                    .getBytes(StandardCharsets.UTF_8);
            try (OutputStream out = request.getOutputStream()) { out.write(body); }
            return request.getResponseCode() == HttpURLConnection.HTTP_OK
                    ? new JSONObject(readResponse(request.getInputStream())) : null;
        } finally {
            request.disconnect();
        }
    }

    private void loadExperiencePage(String query, String visibility, String order, int page) {
        int generation = ++experienceGeneration;
        String path = new Uri.Builder().path("/api/mobile/v1/experiences")
                .appendQueryParameter("q", query).appendQueryParameter("visibility", visibility)
                .appendQueryParameter("order", order).appendQueryParameter("page", Integer.toString(page)).build().toString();
        JSONObject cached = cachedExperience(path);
        if (cached != null) experienceList.pageResult(cached);
        String cookie = CookieManager.getInstance().getCookie(ORIGIN);
        if (!hasSessionCookie(cookie)) return;
        String owner = NativeWorkspace.value(currentSnapshot, "user_id");
        executor.execute(() -> {
            try {
                JSONObject result = readNativeJson(path, cookie);
                cacheExperience(owner, path, result);
                runOnUiThread(() -> {
                    if (generation == experienceGeneration && activeTab == EXPERIENCES_TAB &&
                            cookie.equals(CookieManager.getInstance().getCookie(ORIGIN))) experienceList.pageResult(result);
                });
            } catch (Exception error) {
                runOnUiThread(() -> {
                    if (generation == experienceGeneration && activeTab == EXPERIENCES_TAB)
                        Toast.makeText(this, "暂时无法刷新，已保留当前列表", Toast.LENGTH_SHORT).show();
                });
            }
        });
    }

    private JSONObject cachedExperience(String path) {
        JSONObject snapshot = currentSnapshot;
        JSONArray cache = snapshot == null ? null : snapshot.optJSONArray("experience_cache");
        for (int index = 0; cache != null && index < cache.length(); index++) {
            JSONObject row = cache.optJSONObject(index);
            if (row != null && path.equals(row.optString("path"))) return row.optJSONObject("value");
        }
        return null;
    }

    private void cacheExperience(String owner, String path, JSONObject payload) {
        if (owner.isEmpty()) return;
        localWrites.execute(() -> {
            final int maxCachedChars = 2_000_000;
            int characters = payload.toString().length();
            if (characters > 500_000) return;
            synchronized (nativeStateLock) {
                JSONObject base = currentSnapshot;
                if (base == null || !owner.equals(base.optString("user_id"))) return;
                try {
                    JSONObject next = new JSONObject(base.toString());
                    JSONArray previous = next.optJSONArray("experience_cache"), updated = new JSONArray();
                    updated.put(NativeWorkspace.object("path", path, "value", payload, "fetched_at", java.time.Instant.now().toString()));
                    for (int i = 0; previous != null && i < previous.length() && updated.length() < 30; i++) {
                        JSONObject entry = previous.optJSONObject(i);
                        if (entry == null || path.equals(entry.optString("path"))) continue;
                        int length = entry.toString().length();
                        if (characters + length <= maxCachedChars) {
                            updated.put(entry);
                            characters += length;
                        }
                    }
                    next.put("experience_cache", updated);
                    OfflineStore.save(this, next);
                    currentSnapshot = next;
                } catch (Exception error) {android.util.Log.w("NativeExperience", "Cannot update experience cache", error);}
            }
        });
    }

    private void pickNativeFile(String path, java.util.function.Consumer<JSONObject> received) {
        nativeUploadPath = path;
        nativeUploadResult = received;
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType(path.endsWith("/resume") ? "application/pdf" : "*/*");
        if (!path.endsWith("/resume")) intent.putExtra(Intent.EXTRA_MIME_TYPES,
                new String[]{"text/markdown", "text/plain", "application/pdf", "application/octet-stream"});
        startActivityForResult(intent, NATIVE_UPLOAD_REQUEST);
    }

    private void workspaceRequest(String method, String path, Object body,
                                  java.util.function.Consumer<JSONObject> received) {
        workspaceRequest(method, path, body, received, null);
    }

    private void workspaceRequest(String method, String path, Object body,
                                  java.util.function.Consumer<JSONObject> received,
                                  java.util.function.Consumer<String> failed) {
        workspaceRequest(method, path, body, received, failed, true);
    }

    /** 八股广场的收藏和复习不占用面经的 workspaceBusy 闸门，可以连续点。 */
    private void baguRequest(String method, String path, Object body,
                             java.util.function.Consumer<JSONObject> received,
                             java.util.function.Consumer<String> failed) {
        workspaceRequest(method, path, body, received, failed, false);
    }

    private void workspaceRequest(String method, String path, Object body,
                                  java.util.function.Consumer<JSONObject> received,
                                  java.util.function.Consumer<String> failed, boolean gated) {
        if (gated && workspaceBusy) return;
        boolean ownDetail = "GET".equals(method) && path.startsWith(NativeWorkspace.API + "/experiences/");
        JSONObject cached = ownDetail ? cachedExperience(path) : null;
        String cookie = CookieManager.getInstance().getCookie(ORIGIN);
        if (!hasSessionCookie(cookie)) {
            if (cached != null) received.accept(cached);
            else if (failed != null) failed.accept("请先登录，再发布面经");
            else runOnUiThread(this::showLoggedOutAccount);
            return;
        }
        String owner = NativeWorkspace.value(currentSnapshot, "user_id");
        if (gated) workspaceBusy = true;
        int generation = gated ? ++workspaceGeneration : 0;
        android.app.ProgressDialog upload = body instanceof Uri ? new android.app.ProgressDialog(this) : null;
        if (upload != null) {
            upload.setTitle(path.endsWith("/resume") ? "上传简历" : "解析面经文件");
            upload.setMessage("正在读取文件");
            upload.setProgressStyle(android.app.ProgressDialog.STYLE_HORIZONTAL);
            upload.setMax(100);
            upload.setCancelable(false);
            upload.show();
        }
        executor.execute(() -> {
            HttpURLConnection connection = null;
            long started = android.os.SystemClock.elapsedRealtime();
            int metricStatus = 0;
            String trace = NativePerformance.traceId();
            try {
                connection = (HttpURLConnection) new URL(ORIGIN + path).openConnection();
                connection.setRequestMethod(method);
                connection.setRequestProperty("Cookie", cookie);
                connection.setRequestProperty("Accept", "application/json");
                connection.setRequestProperty("X-Awesome-Client", "android");
                NativePerformance.attachTrace(connection, trace);
                connection.setConnectTimeout(8000);
                connection.setReadTimeout(body instanceof Uri ? 65000 : 12000);
                connection.setInstanceFollowRedirects(false);
                if (body != null) {
                    String csrf = currentCsrf(cookie, 8000, trace);
                    if (csrf == null) throw new IllegalStateException("请重新登录");
                    connection.setRequestProperty("X-CSRF-Token", csrf);
                    connection.setDoOutput(true);
                    if (body instanceof Uri) {
                        sendWorkspaceFile(connection, (Uri) body, path.endsWith("/resume"), upload);
                    } else {
                        String encoded;
                        if (body instanceof java.util.Map) {
                            var builder = new Uri.Builder();
                            ((java.util.Map<?, ?>) body).forEach((key, value) ->
                                    builder.appendQueryParameter(key.toString(), value.toString()));
                            encoded = builder.build().getEncodedQuery();
                            if (encoded == null) encoded = "";
                            connection.setRequestProperty("Content-Type", "application/x-www-form-urlencoded; charset=UTF-8");
                        } else {
                            encoded = body.toString();
                            connection.setRequestProperty("Content-Type", "application/json; charset=UTF-8");
                        }
                        try (OutputStream stream = connection.getOutputStream()) {
                            stream.write(encoded.getBytes(StandardCharsets.UTF_8));
                        }
                    }
                }
                int status = connection.getResponseCode();
                metricStatus = status;
                String redirect = connection.getHeaderField("Location");
                JSONObject result;
                if (status == 303 && redirect != null && redirect.startsWith(NativeWorkspace.EXPERIENCES)) {
                    result = new JSONObject();
                } else if (status == 204) {
                    result = new JSONObject();
                } else if (status >= 200 && status < 300) {
                    result = new JSONObject(readResponse(connection.getInputStream()));
                } else if (status == 401 || status == 403 || status == 303) {
                    throw new NativeSessionExpired();
                } else {
                    String response = readResponse(connection.getErrorStream());
                    Object detail = response.startsWith("{") ? new JSONObject(response).opt("detail") : null;
                    throw new IllegalStateException(detail instanceof String ? (String) detail : "请求失败，请检查填写内容");
                }
                if (ownDetail) cacheExperience(owner, path, result);
                runOnUiThread(() -> {
                    if (upload != null) upload.dismiss();
                    if (gated && generation != workspaceGeneration) return;
                    if (gated) workspaceBusy = false;
                    if (path.startsWith(BASE + "/admin/") && !administrator) return;
                    if (cookie.equals(CookieManager.getInstance().getCookie(ORIGIN))) received.accept(result);
                    else if (failed != null) failed.accept("登录状态已变更，请重新登录");
                });
            } catch (NativeSessionExpired error) {
                runOnUiThread(() -> {
                    if (upload != null) upload.dismiss();
                    if (gated && generation != workspaceGeneration) return;
                    if (gated) workspaceBusy = false;
                    if (failed != null) failed.accept("登录已过期，请重新登录");
                    else expireSession();
                });
            } catch (Exception error) {
                runOnUiThread(() -> {
                    if (upload != null) upload.dismiss();
                    if (gated && generation != workspaceGeneration) return;
                    if (gated) workspaceBusy = false;
                    if (cached != null && error instanceof java.io.IOException &&
                            cookie.equals(CookieManager.getInstance().getCookie(ORIGIN))) {
                        received.accept(cached);
                        Toast.makeText(this, "已打开本机缓存", Toast.LENGTH_SHORT).show();
                        return;
                    }
                    String message = error instanceof IllegalStateException ? error.getMessage() : "暂时无法连接，请重试";
                    if (failed != null) failed.accept(message);
                    else Toast.makeText(this, message, Toast.LENGTH_LONG).show();
                });
            } finally {
                if (connection != null) connection.disconnect();
                performance.record(NativePerformance.workspaceNode(path, method), "request", started, metricStatus, trace);
                if (cookie.equals(sessionCookie)) performance.flush(cookie, sessionCsrf);
            }
        });
    }

    private void sendWorkspaceFile(HttpURLConnection connection, Uri uri, boolean isResume,
                                   android.app.ProgressDialog progress) throws Exception {
        int limit = (isResume ? 20 : 5) * 1024 * 1024;
        String filename = isResume ? "resume.pdf" : "面经.md";
        try (android.database.Cursor cursor = getContentResolver().query(uri,
                new String[]{android.provider.OpenableColumns.DISPLAY_NAME}, null, null, null)) {
            if (cursor != null && cursor.moveToFirst() && !cursor.isNull(0)) filename = cursor.getString(0);
        }
        String safeName = filename.replaceAll("[\\r\\n\"\\\\/]", "_");
        String lower = safeName.toLowerCase(java.util.Locale.ROOT);
        boolean pdf = lower.endsWith(".pdf") || "application/pdf".equals(getContentResolver().getType(uri));
        if (isResume && !pdf || !isResume && !pdf && !lower.endsWith(".md") && !lower.endsWith(".markdown"))
            throw new IllegalStateException(isResume ? "请选择 PDF 文件" : "请选择 Markdown 或 PDF 文件");
        if (pdf && !lower.endsWith(".pdf")) safeName += ".pdf";
        byte[] data;
        try (InputStream stream = getContentResolver().openInputStream(uri);
             ByteArrayOutputStream buffer = new ByteArrayOutputStream()) {
            if (stream == null) throw new IllegalStateException("无法读取文件");
            byte[] chunk = new byte[16 * 1024];
            int count;
            while ((count = stream.read(chunk)) >= 0) {
                if (buffer.size() + count > limit) throw new IllegalStateException("文件超过 " + limit / (1024 * 1024) + " MB");
                buffer.write(chunk, 0, count);
            }
            data = buffer.toByteArray();
        }
        if (pdf && !NativeResume.isPdf(data)) throw new IllegalStateException("PDF 文件格式无效");
        String boundary = "awesome-" + java.util.UUID.randomUUID();
        byte[] header = ("--" + boundary + "\r\nContent-Disposition: form-data; name=\"" +
                (isResume ? "resume" : "file") + "\"; filename=\"" + safeName +
                "\"\r\nContent-Type: " + (pdf ? "application/pdf" : "text/markdown") +
                "\r\n\r\n").getBytes(StandardCharsets.UTF_8);
        byte[] tail = ("\r\n--" + boundary + "--\r\n").getBytes(StandardCharsets.UTF_8);
        connection.setRequestProperty("Content-Type", "multipart/form-data; boundary=" + boundary);
        connection.setFixedLengthStreamingMode(header.length + data.length + tail.length);
        runOnUiThread(() -> progress.setMessage("正在上传"));
        try (OutputStream stream = connection.getOutputStream()) {
            stream.write(header);
            int last = -1;
            for (int offset = 0; offset < data.length; offset += 16 * 1024) {
                int size = Math.min(16 * 1024, data.length - offset);
                stream.write(data, offset, size);
                int percent = (offset + size) * 100 / data.length;
                if (percent != last) runOnUiThread(() -> progress.setProgress(percent));
                last = percent;
            }
            stream.write(tail);
        }
        runOnUiThread(() -> progress.setMessage("服务器正在解析"));
    }

    private JSONObject readNativeJson(String path, String cookie) throws Exception {
        return readNativeJson(path, cookie, NativePerformance.traceId());
    }

    private JSONObject readNativeJson(String path, String cookie, String trace) throws Exception {
        long started = SystemClock.elapsedRealtime();
        int status = 0;
        HttpURLConnection connection = (HttpURLConnection) new URL(ORIGIN + path).openConnection();
        try {
            connection.setRequestProperty("Cookie", cookie);
            connection.setRequestProperty("Accept", "application/json");
            connection.setRequestProperty("X-Awesome-Client", "android");
            NativePerformance.attachTrace(connection, trace);
            connection.setConnectTimeout(8000);
            connection.setReadTimeout(10000);
            connection.setInstanceFollowRedirects(false);
            status = connection.getResponseCode();
            if (status == 401 || status == 303) throw new NativeSessionExpired();
            if (status != 200) throw new java.io.IOException("无法读取数据");
            return new JSONObject(readResponse(connection.getInputStream()));
        } finally {
            connection.disconnect();
            performance.record(NativePerformance.workspaceNode(path, "GET"), "request", started, status, trace);
            if (cookie.equals(sessionCookie)) performance.flush(cookie, sessionCsrf);
        }
    }

    private static final class NativeSessionExpired extends java.io.IOException {}

    private void loadExportPdf() {
        if (exportExperienceId == null) return;
        String id = exportExperienceId;
        String query = exportScreen.query();
        int generation = ++exportGeneration;
        exportScreen.setLoading();
        String cookie = CookieManager.getInstance().getCookie(ORIGIN);
        if (cookie == null || cookie.isEmpty()) {
            exportScreen.setError("请先登录后导出");
            return;
        }
        executor.execute(() -> {
            HttpURLConnection connection = null;
            File file = null;
            try {
                file = File.createTempFile("experience-export-", ".pdf", getCacheDir());
                String source = ORIGIN + BASE + "/experiences/" + Uri.encode(id) + "/export.pdf?" + query;
                connection = (HttpURLConnection) new URL(source).openConnection();
                connection.setRequestProperty("Cookie", cookie);
                connection.setRequestProperty("X-Awesome-Client", "android");
                connection.setConnectTimeout(8000);
                connection.setReadTimeout(20000);
                connection.setInstanceFollowRedirects(false);
                if (connection.getResponseCode() != 200 ||
                        connection.getContentType() == null ||
                        !connection.getContentType().startsWith("application/pdf"))
                    throw new IllegalStateException("导出失败，请确认登录状态后重试");
                try (InputStream input = connection.getInputStream();
                     OutputStream output = new FileOutputStream(file)) { copy(input, output); }
                File ready = file;
                runOnUiThread(() -> {
                    if (generation != exportGeneration || exportScreen.getVisibility() != View.VISIBLE) {
                        ready.delete();
                        return;
                    }
                    try { exportScreen.open(ready); }
                    catch (Exception error) {
                        ready.delete();
                        exportScreen.setError("PDF 无法预览，请重试");
                    }
                });
            } catch (Exception error) {
                if (file != null) file.delete();
                runOnUiThread(() -> {
                    if (generation == exportGeneration)
                        exportScreen.setError(error.getMessage() == null ? "导出失败" : error.getMessage());
                });
            } finally {
                if (connection != null) connection.disconnect();
            }
        });
    }

    private void saveExportPage() {
        if (exportScreen.bitmap() == null) return;
        Intent save = new Intent(Intent.ACTION_CREATE_DOCUMENT);
        save.addCategory(Intent.CATEGORY_OPENABLE);
        save.setType("image/png");
        save.putExtra(Intent.EXTRA_TITLE, "面经-第" + exportScreen.pageNumber() + "页.png");
        startActivityForResult(save, PAGE_IMAGE_REQUEST);
    }

    private void saveExportPdf() {
        if (exportScreen.pdfFile() == null) return;
        Intent save = new Intent(Intent.ACTION_CREATE_DOCUMENT);
        save.addCategory(Intent.CATEGORY_OPENABLE);
        save.setType("application/pdf");
        save.putExtra(Intent.EXTRA_TITLE, "面经.pdf");
        startActivityForResult(save, EXPORT_PDF_REQUEST);
    }

    private void showDeviceStatus() {
        String synced = OfflineStore.prefs(this).getString("synced_at", "尚未同步");
        String calendarTime = currentSnapshot == null ? synced : currentSnapshot.optString("calendar_server_time", synced);
        String until = OfflineStore.prefs(this).getString("reminder_until", "尚未排期");
        try {until = OffsetDateTime.parse(until).atZoneSameInstant(CalendarProjection.DISPLAY_ZONE).toLocalDate().toString();}
        catch (java.time.DateTimeException ignored) { }
        String limited = OfflineStore.prefs(this).getBoolean("reminder_limited", false) ? "（达到 500 条上限）" : "";
        String notices = Build.VERSION.SDK_INT < 33 ||
                checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED
                ? "允许" : "未允许";
        String exact = "系统允许";
        if (Build.VERSION.SDK_INT >= 31) {
            AlarmManager alarms = (AlarmManager) getSystemService(ALARM_SERVICE);
            exact = alarms.canScheduleExactAlarms() ? "系统允许" : "未允许，提醒可能延迟";
        }
        new AlertDialog.Builder(this)
                .setTitle("本机同步与提醒")
                .setMessage("日历最近同步：" + calendarTime + "\n通知权限：" + notices + "\n精确提醒：" + exact +
                        "\n提醒覆盖至：" + until + limited)
                .setNeutralButton("系统权限", (dialog, which) -> startActivity(new Intent(
                        Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                        Uri.parse("package:" + getPackageName()))))
                .setNegativeButton("关闭", null)
                .setPositiveButton("重新同步", (dialog, which) -> {
                    fullNativeRefresh.set(true);
                    syncSnapshot(true);
                })
                .show();
    }

    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request == NativeAppUpdate.INSTALL_PERMISSION_REQUEST && appUpdate != null) {
            appUpdate.permissionReturned();
            return;
        }
        if (request == NATIVE_UPLOAD_REQUEST) {
            String path = nativeUploadPath;
            var received = nativeUploadResult;
            nativeUploadPath = null;
            nativeUploadResult = null;
            if (result == RESULT_OK && data != null && data.getData() != null && path != null && received != null)
                workspaceRequest("POST", path, data.getData(), received);
        } else if (request == UNLOCK_REQUEST && result == RESULT_OK) {
            displayOffline(false);
        } else if (request == DOWNLOAD_REQUEST && result == RESULT_OK && data != null && downloadUrl != null) {
            Uri destination = data.getData();
            String source = downloadUrl;
            downloadUrl = null;
            String cookie = CookieManager.getInstance().getCookie(ORIGIN);
            executor.execute(() -> {
                HttpURLConnection connection = null;
                try {
                    connection = (HttpURLConnection) new URL(source).openConnection();
                    connection.setRequestProperty("Cookie", cookie == null ? "" : cookie);
                    connection.setInstanceFollowRedirects(false);
                    if (connection.getResponseCode() != 200) return;
                    try (InputStream input = connection.getInputStream();
                         OutputStream output = getContentResolver().openOutputStream(destination)) {
                        if (output != null) copy(input, output);
                    }
                } catch (Exception ignored) {
                    // The export remains available online for another attempt.
                } finally {
                    if (connection != null) connection.disconnect();
                }
            });
        } else if (request == PAGE_IMAGE_REQUEST && result == RESULT_OK && data != null) {
            Bitmap bitmap = exportScreen.bitmap();
            if (bitmap != null) try (OutputStream output = getContentResolver().openOutputStream(data.getData())) {
                if (output == null || !bitmap.compress(Bitmap.CompressFormat.PNG, 100, output))
                    throw new IllegalStateException("图片保存失败");
                Toast.makeText(this, "本页图片已保存", Toast.LENGTH_SHORT).show();
            } catch (Exception error) {
                Toast.makeText(this, "图片保存失败", Toast.LENGTH_LONG).show();
            }
        } else if (request == EXPORT_PDF_REQUEST && result == RESULT_OK && data != null) {
            File source = exportScreen.pdfFile();
            if (source != null) executor.execute(() -> {
                try (InputStream input = new java.io.FileInputStream(source);
                     OutputStream output = getContentResolver().openOutputStream(data.getData())) {
                    if (output == null) throw new IllegalStateException();
                    copy(input, output);
                    runOnUiThread(() -> Toast.makeText(this, "PDF 已保存", Toast.LENGTH_SHORT).show());
                } catch (Exception error) {
                    runOnUiThread(() -> Toast.makeText(this, "PDF 保存失败", Toast.LENGTH_LONG).show());
                }
            });
        }
    }

    @Override public void onRequestPermissionsResult(int request, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(request, permissions, results);
        if (request == NOTICE_REQUEST && (results.length == 0 || results[0] != PackageManager.PERMISSION_GRANTED)) {
            Toast.makeText(this, "通知权限未开启，本机不会显示日程提醒", Toast.LENGTH_LONG).show();
        }
        if (request == NativeQuickRecord.REQUEST_MIC && quickRecord != null) {
            quickRecord.onPermissionResult(results.length > 0 && results[0] == PackageManager.PERMISSION_GRANTED);
        }
        if (request == VOICE_MIC_REQUEST) {
            boolean granted = results.length > 0 && results[0] == PackageManager.PERMISSION_GRANTED;
            Toast.makeText(this, granted ? "麦克风权限已开启，请再次按住说话" : "未开启麦克风权限，无法使用语音",
                    Toast.LENGTH_SHORT).show();
        }
    }

    private static void copy(InputStream input, OutputStream output) throws Exception {
        byte[] block = new byte[8192];
        int read;
        while ((read = input.read(block)) >= 0) output.write(block, 0, read);
    }

    @SuppressLint("GestureBackNavigation")
    @Override public void onBackPressed() {
        handleBack();
    }

    private void handleBack() {
        if (authScreen != null && authScreen.showing()) {
            hideAuthScreen();
            return;
        }
        if (voiceCapture != null && voiceCapture.isActive()) {
            cancelVoiceInput();
            navigation.setVisibility(View.VISIBLE);
            return;
        }
        if (experienceHub.getVisibility() == View.VISIBLE) {
            if (!experienceHub.goBack()) selectTab(CALENDAR_TAB);
        } else if (experienceList.getVisibility() == View.VISIBLE) {
            showExperienceHub();
        } else if (exportScreen.getVisibility() == View.VISIBLE) {
            leaveExport();
        } else if (eventScreen.getVisibility() == View.VISIBLE) {
            activeTab = CALENDAR_TAB;
            updateNavigation();
            showNative(true);
        } else if (offlineVisible) {
            retryConnection();
        } else if (dashboard.getVisibility() == View.VISIBLE && !dashboard.showingCalendar()) {
            showNative(true);
        } else if (activeTab == ACCOUNT_TAB) {
            selectTab(CALENDAR_TAB);
        } else {
            finish();
        }
    }

    @Override protected void onDestroy() {
        calendarEvents.close();
        if (appUpdate != null) appUpdate.close();
        cancelVoiceInput();
        if (localSpeech != null) localSpeech.close();
        stopBackgroundSync();
        SyncBridge.clear();
        syncHandler.removeCallbacksAndMessages(null);
        workspace.close();
        resume.close();
        performance.close();
        exportScreen.close();
        executor.shutdown();
        localWrites.shutdown();
        voiceNetwork.shutdownNow();
        if (noteImages != null) noteImages.close();
        super.onDestroy();
    }

    @Override protected void onResume() {
        super.onResume();
        calendarForeground = true;
        if (appUpdate != null) appUpdate.setForeground(true);
        if (!initialHomePending && currentSnapshot != null) {
            resumePendingNow.set(true);
            syncSnapshot(false);
        }
        startBackgroundSync();
        startForegroundCalendar();
        flushBaguFavorites();
    }

    private boolean openLauncherEntry(Intent intent) {
        String action = intent.getAction();
        if (LauncherEntries.TODAY.equals(action)) {
            selectTab(CALENDAR_TAB);
            dashboard.showToday();
        } else if (LauncherEntries.ADD.equals(action)) {
            if (eventScreen.getVisibility() != View.VISIBLE || eventScreen.editingEventId() != null)
                selectTab(ADD_TAB);
        } else if (LauncherEntries.TODOS.equals(action)) {
            activeTab = CALENDAR_TAB;
            updateNavigation();
            dashboard.showToday();
            showNative(false);
        } else if (LauncherEntries.VOICE.equals(action)) {
            if (eventScreen.getVisibility() != View.VISIBLE || eventScreen.editingEventId() != null)
                selectTab(ADD_TAB);
            addVoiceButton.requestFocus();
            Toast.makeText(this, R.string.widget_hold_to_record, Toast.LENGTH_LONG).show();
        } else if (LauncherEntries.PLAZA.equals(action)) {
            selectTab(EXPERIENCES_TAB);
        } else {
            return false;
        }
        return true;
    }

    @Override protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        if (openLauncherEntry(intent)) return;
        String eventId = intent.getStringExtra("event_id");
        if (eventId != null) {
            pendingEventId = eventId;
            syncSnapshot(true);
        }
    }
}
