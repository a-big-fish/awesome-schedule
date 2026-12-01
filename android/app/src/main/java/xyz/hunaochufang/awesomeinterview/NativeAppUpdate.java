package xyz.hunaochufang.awesomeinterview;

import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.content.pm.Signature;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.security.MessageDigest;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** The public update feed is independent of account and schedule requests. */
final class NativeAppUpdate {
    static final int INSTALL_PERMISSION_REQUEST = 29;
    private static final long MAX_APK_BYTES = 512L * 1024 * 1024;
    private static final int MAX_FEED_BYTES = 32 * 1024;
    private final Activity activity;
    private final Runnable render;
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private Release latest;
    private File ready;
    private String status = "";
    private boolean checking;
    private boolean downloading;
    private boolean waitingForPermission;
    private boolean foreground;
    private boolean closed;

    NativeAppUpdate(Activity activity, Runnable render) {
        this.activity = activity;
        this.render = render;
    }

    boolean available() { return latest != null; }
    boolean busy() { return checking || downloading || waitingForPermission; }
    String status() { return status; }
    boolean readyToInstall() { return ready != null && ready.isFile(); }

    void check(boolean manual) {
        if (closed || busy()) return;
        checking = true;
        if (manual || latest == null) setStatus("正在检查更新…");
        else render.run();
        worker.execute(() -> {
            try {
                Release release = fetchRelease();
                post(() -> {
                    checking = false;
                    if (release == null || latest == null || !release.sha256.equals(latest.sha256)) ready = null;
                    latest = release != null && release.versionCode > BuildConfig.VERSION_CODE ? release : null;
                    setStatus(latest != null ? String.format(Locale.ROOT, "发现新版本 %s · %.1f MB",
                            latest.versionName, latest.size / 1_000_000.0)
                            : release == null ? "更新源暂无可用版本" : "当前已是最新版本");
                });
            } catch (Exception error) {
                post(() -> {
                    checking = false;
                    setStatus(error instanceof UpdateException ? error.getMessage()
                            : "无法检查更新，请检查网络后重试。");
                });
            }
        });
    }

    void install() {
        if (closed || latest == null || busy()) return;
        if (!activity.getPackageManager().canRequestPackageInstalls()) {
            waitingForPermission = true;
            setStatus("请在系统设置中允许此应用安装更新。");
            try {
                Intent settings = new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                        Uri.parse("package:" + activity.getPackageName()));
                activity.startActivityForResult(settings, INSTALL_PERMISSION_REQUEST);
            } catch (RuntimeException error) {
                waitingForPermission = false;
                setStatus("无法打开安装授权设置。请在系统设置中允许此应用安装更新。");
            }
            return;
        }
        if (readyToInstall()) {
            openInstaller(ready);
            return;
        }
        Release release = latest;
        downloading = true;
        setStatus("正在下载更新…");
        worker.execute(() -> {
            try {
                File file = download(release);
                post(() -> {
                    ready = file;
                    downloading = false;
                    if (foreground) openInstaller(file);
                    else setStatus("更新已下载，可以安装。");
                });
            } catch (Exception error) {
                post(() -> {
                    downloading = false;
                    setStatus(error instanceof UpdateException ? error.getMessage()
                            : "更新下载失败，请检查网络和存储空间后重试。");
                });
            }
        });
    }

    void permissionReturned() {
        if (!waitingForPermission) return;
        waitingForPermission = false;
        if (activity.getPackageManager().canRequestPackageInstalls()) install();
        else setStatus("安装权限未开启，可再次点「下载并安装」。");
    }

    void setForeground(boolean value) { foreground = value; }

    void close() {
        closed = true;
        worker.shutdownNow();
    }

    private Release fetchRelease() throws Exception {
        HttpURLConnection request = connect("latest-" + BuildConfig.ANDROID_UPDATE_ABI + ".json");
        try {
            int code = request.getResponseCode();
            if (code == 404) return null;
            if (code != 200) throw new IOException("HTTP " + code);
            try (InputStream input = request.getInputStream();
                 ByteArrayOutputStream data = new ByteArrayOutputStream()) {
                byte[] buffer = new byte[4096];
                for (int count; (count = input.read(buffer)) >= 0; ) {
                    if (data.size() + count > MAX_FEED_BYTES) throw new UpdateException("更新信息大小异常。");
                    data.write(buffer, 0, count);
                }
                Release release = new Release(new JSONObject(new String(data.toByteArray(), StandardCharsets.UTF_8)));
                if (release.versionCode > BuildConfig.VERSION_CODE) {
                    if (release.minSdk > Build.VERSION.SDK_INT) {
                        throw new UpdateException("新版需要更高的 Android 版本。");
                    }
                    if (!release.signer.equals(installedSigner())) {
                        throw new UpdateException("新版签名与已安装版本不同，无法覆盖安装。");
                    }
                } else {
                    new File(UpdateApkProvider.directory(activity), release.sha256 + ".apk").delete();
                }
                return release;
            } catch (org.json.JSONException error) {
                throw new UpdateException("更新信息格式错误，请稍后重试。");
            }
        } finally {
            request.disconnect();
        }
    }

    private File download(Release release) throws Exception {
        File directory = UpdateApkProvider.directory(activity);
        Files.createDirectories(directory.toPath());
        File apk = new File(directory, release.sha256 + ".apk");
        if (apk.isFile() && apk.length() == release.size && digest(apk).equals(release.sha256)) {
            verifyPackage(apk, release);
            return apk;
        }
        // A private, unique partial file avoids sharing unverified bytes with the installer.
        File partial = File.createTempFile("download-", ".apk", directory);
        HttpURLConnection request = null;
        try {
            request = connect(release.filename);
            if (request.getResponseCode() != 200) throw new IOException("APK unavailable");
            long length = request.getContentLengthLong();
            if (length >= 0 && length != release.size) throw new UpdateException("安装包大小不匹配。");
            MessageDigest hash = MessageDigest.getInstance("SHA-256");
            long written = 0;
            try (InputStream input = request.getInputStream();
                 OutputStream output = Files.newOutputStream(partial.toPath())) {
                byte[] buffer = new byte[64 * 1024];
                int lastProgress = 0;
                for (int count; (count = input.read(buffer)) >= 0; ) {
                    if (Thread.currentThread().isInterrupted()) throw new IOException("Download cancelled");
                    written += count;
                    if (written > release.size) throw new UpdateException("安装包大小不匹配。");
                    hash.update(buffer, 0, count);
                    output.write(buffer, 0, count);
                    int percent = (int) (written * 100 / release.size);
                    if (percent - lastProgress >= 5) {
                        lastProgress = percent;
                        post(() -> setStatus("正在下载更新 · " + percent + "%"));
                    }
                }
            }
            if (written != release.size || !hex(hash.digest()).equals(release.sha256)) {
                throw new UpdateException("安装包校验失败，请重新下载。");
            }
            post(() -> setStatus("正在验证安装包…"));
            verifyPackage(partial, release);
            Files.move(partial.toPath(), apk.toPath(), StandardCopyOption.REPLACE_EXISTING);
            File[] old = directory.listFiles((dir, name) ->
                    name.matches("[a-f0-9]{64}\\.apk") && !name.equals(apk.getName()));
            if (old != null) for (File file : old) file.delete();
            return apk;
        } finally {
            if (request != null) request.disconnect();
            partial.delete();
        }
    }

    private void verifyPackage(File apk, Release release) throws Exception {
        PackageManager manager = activity.getPackageManager();
        PackageInfo archive = manager.getPackageArchiveInfo(apk.getAbsolutePath(), certificateFlag());
        if (archive == null || !activity.getPackageName().equals(archive.packageName)
                || versionCode(archive) != release.versionCode
                || !release.versionName.equals(archive.versionName)) {
            throw new UpdateException("安装包与更新信息不一致。");
        }
        if (!release.signer.equals(signer(archive)) || !release.signer.equals(installedSigner())) {
            throw new UpdateException("安装包签名与当前应用不一致。");
        }
    }

    private void openInstaller(File apk) {
        Intent intent = new Intent(Intent.ACTION_VIEW)
                .setDataAndType(UpdateApkProvider.uri(activity, apk), UpdateApkProvider.CONTENT_TYPE)
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        ResolveInfo resolved = activity.getPackageManager().resolveActivity(intent,
                PackageManager.MATCH_DEFAULT_ONLY | PackageManager.MATCH_SYSTEM_ONLY);
        if (resolved == null || resolved.activityInfo == null) {
            setStatus("未找到系统安装程序。");
            return;
        }
        intent.setClassName(resolved.activityInfo.packageName, resolved.activityInfo.name);
        try {
            activity.startActivity(intent);
            setStatus("更新已下载，可在系统安装页面确认。");
        } catch (RuntimeException error) {
            setStatus("无法打开系统安装程序，请重试。");
        }
    }

    private static HttpURLConnection connect(String filename) throws IOException {
        HttpURLConnection request = (HttpURLConnection) new URL(BuildConfig.ANDROID_UPDATE_FEED + filename)
                .openConnection();
        request.setInstanceFollowRedirects(false);
        request.setConnectTimeout(8_000);
        request.setReadTimeout(20_000);
        request.setUseCaches(false);
        request.setRequestProperty("Cache-Control", "no-cache");
        request.setRequestProperty("Accept-Encoding", "identity");
        return request;
    }

    private String installedSigner() throws Exception {
        return signer(activity.getPackageManager().getPackageInfo(activity.getPackageName(), certificateFlag()));
    }

    @SuppressWarnings("deprecation")
    private static int certificateFlag() {
        return Build.VERSION.SDK_INT >= 28 ? PackageManager.GET_SIGNING_CERTIFICATES : PackageManager.GET_SIGNATURES;
    }

    @SuppressWarnings("deprecation")
    private static String signer(PackageInfo info) throws Exception {
        Signature[] signatures = Build.VERSION.SDK_INT >= 28
                ? info.signingInfo == null ? null : info.signingInfo.getApkContentsSigners()
                : info.signatures;
        if (signatures == null || signatures.length != 1) {
            throw new UpdateException("无法验证安装包的签名证书。");
        }
        return hex(MessageDigest.getInstance("SHA-256").digest(signatures[0].toByteArray()));
    }

    @SuppressWarnings("deprecation")
    private static long versionCode(PackageInfo info) {
        return Build.VERSION.SDK_INT >= 28 ? info.getLongVersionCode() : info.versionCode;
    }

    private static String digest(File file) throws Exception {
        MessageDigest hash = MessageDigest.getInstance("SHA-256");
        try (InputStream input = Files.newInputStream(file.toPath())) {
            byte[] buffer = new byte[64 * 1024];
            for (int count; (count = input.read(buffer)) >= 0; ) hash.update(buffer, 0, count);
        }
        return hex(hash.digest());
    }

    private static String hex(byte[] bytes) {
        StringBuilder text = new StringBuilder(bytes.length * 2);
        for (byte value : bytes) {
            text.append(Character.forDigit((value >>> 4) & 15, 16));
            text.append(Character.forDigit(value & 15, 16));
        }
        return text.toString();
    }

    private void setStatus(String text) {
        status = text;
        render.run();
    }

    private void post(Runnable action) {
        activity.runOnUiThread(() -> {
            if (!closed && !activity.isFinishing()) action.run();
        });
    }

    private static final class Release {
        final long versionCode;
        final String versionName;
        final String filename;
        final long size;
        final String sha256;
        final String signer;
        final int minSdk;

        Release(JSONObject data) throws Exception {
            versionCode = data.getLong("version_code");
            versionName = data.getString("version_name");
            filename = data.getString("filename");
            size = data.getLong("size");
            sha256 = data.getString("sha256").toLowerCase(Locale.ROOT);
            signer = data.getString("signer_sha256").toLowerCase(Locale.ROOT);
            minSdk = data.getInt("min_sdk");
            if (data.getInt("schema_version") != 1 || !BuildConfig.APPLICATION_ID.equals(data.getString("package_name"))
                    || !BuildConfig.ANDROID_UPDATE_ABI.equals(data.getString("abi"))
                    || !filename.matches("[A-Za-z0-9][A-Za-z0-9._-]{0,150}\\.apk")
                    || !sha256.matches("[a-f0-9]{64}") || !signer.matches("[a-f0-9]{64}")
                    || size <= 0 || size > MAX_APK_BYTES || minSdk <= 0
                    || versionCode <= 0 || versionName.trim().isEmpty() || versionName.length() > 128) {
                throw new UpdateException("更新信息校验失败，请稍后重试。");
            }
        }
    }

    private static final class UpdateException extends IOException {
        UpdateException(String message) { super(message); }
    }
}
