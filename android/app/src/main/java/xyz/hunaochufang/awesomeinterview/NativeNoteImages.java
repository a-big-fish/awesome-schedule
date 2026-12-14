package xyz.hunaochufang.awesomeinterview;

import android.app.Activity;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.text.TextUtils;
import android.view.View;
import android.webkit.CookieManager;
import android.widget.Button;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.Objects;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.function.Supplier;
import java.util.regex.Pattern;

/** Displays plain event notes and the private image markers shared with Web and Windows. */
final class NativeNoteImages {
    private static final Pattern MARKER = Pattern.compile(
            "!\\[备注图片\\]\\((/my-schedule/note-images/[0-9a-f]{64}\\.(png|jpeg|gif|webp))\\)");
    private static final int MAX_BYTES = 8 * 1024 * 1024;
    private static final int MAX_PIXELS = 24_000_000;
    private static final int PREVIEW_EDGE = 1600;

    private final Activity activity;
    private final String origin;
    private final Supplier<String> currentOwner;
    private final ExecutorService loader = Executors.newSingleThreadExecutor();

    NativeNoteImages(Activity activity, String origin, Supplier<String> currentOwner) {
        this.activity = activity;
        this.origin = origin;
        this.currentOwner = currentOwner;
    }

    void close() {
        loader.shutdownNow();
    }

    void bindPreviews(android.widget.EditText input, LinearLayout preview) {
        input.addTextChangedListener(new android.text.TextWatcher() {
            private java.util.List<String> previous = new java.util.ArrayList<>();

            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) {}
            @Override public void afterTextChanged(android.text.Editable content) {
                java.util.List<String> markers = new java.util.ArrayList<>();
                var matcher = MARKER.matcher(content);
                while (matcher.find()) markers.add(matcher.group());
                if (previous.equals(markers)) return;
                previous = markers;
                preview.removeAllViews();
                for (String marker : markers) render(preview, marker, true);
            }
        });
    }

    void render(LinearLayout parent, String note, boolean compact) {
        var markers = MARKER.matcher(note);
        String owner = currentOwner.get();
        int position = 0;
        while (markers.find()) {
            addText(parent, note.substring(position, markers.start()), compact);
            parent.addView(new Preview(owner, markers.group(1), "image/" + markers.group(2)));
            position = markers.end();
        }
        addText(parent, note.substring(position), compact);
    }

    private void addText(LinearLayout parent, String value, boolean compact) {
        if (value.trim().isEmpty()) return;
        TextView text = NativeScheduleUi.text(parent.getContext(), value, compact ? 14 : 16,
                NativeScheduleUi.INK, false);
        if (compact) {
            text.setMaxLines(4);
            text.setEllipsize(TextUtils.TruncateAt.END);
        } else {
            text.setLineSpacing(NativeScheduleUi.dp(activity, 4), 1f);
            text.setTextIsSelectable(true);
        }
        parent.addView(text);
    }

    private final class Preview extends LinearLayout {
        private final String owner;
        private final String path;
        private final String mimeType;
        private final TextView status;
        private final ImageView image;
        private final Button retry;
        private int generation;

        Preview(String owner, String path, String mimeType) {
            super(activity);
            this.owner = owner;
            this.path = path;
            this.mimeType = mimeType;
            setOrientation(VERTICAL);
            int padding = NativeScheduleUi.dp(activity, 8);
            setPadding(0, padding, 0, padding);
            status = NativeScheduleUi.text(activity, "正在加载备注图片…", 14, NativeScheduleUi.MUTED, false);
            status.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
            addView(status);
            image = new ImageView(activity);
            image.setContentDescription("备注图片");
            image.setAdjustViewBounds(true);
            image.setScaleType(ImageView.ScaleType.FIT_CENTER);
            image.setMaxHeight(NativeScheduleUi.dp(activity, 280));
            image.setVisibility(GONE);
            addView(image, new LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT));
            retry = NativeButtons.make(activity, "重试加载图片", NativeButtons.Role.OUTLINED);
            retry.setVisibility(GONE);
            retry.setOnClickListener(v -> load());
            addView(retry);
        }

        @Override protected void onAttachedToWindow() {
            super.onAttachedToWindow();
            load();
        }

        @Override protected void onDetachedFromWindow() {
            generation++;
            image.setImageDrawable(null);
            super.onDetachedFromWindow();
        }

        private void load() {
            int request = ++generation;
            String cookie = CookieManager.getInstance().getCookie(origin);
            retry.setVisibility(GONE);
            status.setVisibility(VISIBLE);
            image.setVisibility(GONE);
            if (owner.isEmpty() || cookie == null || cookie.trim().isEmpty() || !owner.equals(currentOwner.get())) {
                failed("登录后可查看备注图片。");
                return;
            }
            status.setText("正在加载备注图片…");
            if (loader.isShutdown()) return;
            loader.execute(() -> {
                Bitmap bitmap = null;
                String error = null;
                try {
                    bitmap = download(path, mimeType, cookie);
                } catch (IOException exception) {
                    error = exception instanceof Unavailable unavailable ? unavailable.getMessage()
                            : "备注图片加载失败。";
                }
                Bitmap result = bitmap;
                String message = error;
                activity.runOnUiThread(() -> {
                    if (request != generation || !isAttachedToWindow() || !owner.equals(currentOwner.get())
                            || !Objects.equals(cookie, CookieManager.getInstance().getCookie(origin))) return;
                    if (result == null) {
                        failed(message);
                        return;
                    }
                    image.setImageBitmap(result);
                    image.setVisibility(VISIBLE);
                    status.setVisibility(GONE);
                });
            });
        }

        private void failed(String message) {
            status.setText(message);
            retry.setVisibility(VISIBLE);
        }
    }

    private Bitmap download(String path, String mimeType, String cookie) throws IOException {
        HttpURLConnection connection = (HttpURLConnection) new URL(origin + path).openConnection();
        try {
            connection.setRequestProperty("Cookie", cookie);
            connection.setRequestProperty("Accept", mimeType);
            connection.setRequestProperty("X-Awesome-Client", "android");
            connection.setInstanceFollowRedirects(false);
            connection.setConnectTimeout(8_000);
            connection.setReadTimeout(10_000);
            int status = connection.getResponseCode();
            if (status == 401 || status == 403 || status / 100 == 3)
                throw new Unavailable("重新登录后可查看备注图片。");
            if (status == 404) throw new Unavailable("备注图片已不可用。");
            if (status != 200 || !mimeType.equals(connection.getContentType())
                    || connection.getContentLengthLong() > MAX_BYTES) throw new IOException("invalid image response");
            try (InputStream input = connection.getInputStream()) {
                ByteArrayOutputStream output = new ByteArrayOutputStream();
                byte[] buffer = new byte[8192];
                for (int count; (count = input.read(buffer)) != -1; ) {
                    if (output.size() + count > MAX_BYTES) throw new IOException("image too large");
                    output.write(buffer, 0, count);
                }
                return decode(output.toByteArray(), mimeType);
            }
        } finally {
            connection.disconnect();
        }
    }

    private static Bitmap decode(byte[] content, String mimeType) throws IOException {
        BitmapFactory.Options options = new BitmapFactory.Options();
        options.inJustDecodeBounds = true;
        BitmapFactory.decodeByteArray(content, 0, content.length, options);
        if (options.outWidth <= 0 || options.outHeight <= 0 || !mimeType.equals(options.outMimeType)
                || (long) options.outWidth * options.outHeight > MAX_PIXELS) {
            throw new IOException("invalid image");
        }
        int edge = Math.max(options.outWidth, options.outHeight);
        options.inSampleSize = 1;
        while (edge / options.inSampleSize > PREVIEW_EDGE) options.inSampleSize *= 2;
        options.inJustDecodeBounds = false;
        Bitmap bitmap = BitmapFactory.decodeByteArray(content, 0, content.length, options);
        if (bitmap == null) throw new IOException("invalid image");
        return bitmap;
    }

    private static final class Unavailable extends IOException {
        Unavailable(String message) { super(message); }
    }
}
