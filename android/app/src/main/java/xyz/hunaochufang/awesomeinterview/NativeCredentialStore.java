package xyz.hunaochufang.awesomeinterview;

import android.content.Context;
import android.content.SharedPreferences;

import org.json.JSONObject;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.security.MessageDigest;
import java.util.Locale;

/**
 * Remembers the last account and password on this device only.
 *
 * <p>The password is encrypted with the shared Keystore AES-GCM key and written to
 * {@code noBackupFilesDir}, so it never leaves the phone and is never backed up. Each account
 * gets its own file, and switching accounts removes the previous one.</p>
 */
final class NativeCredentialStore {
    private static final String PREFS = "login-remember";
    private static final String ACCOUNT = "account";
    private static final String PREFIX = "login-";

    private NativeCredentialStore() { }

    private static SharedPreferences prefs(Context context) {
        return context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    /** The account whose password is remembered, or an empty string. */
    static String account(Context context) {
        String account = prefs(context).getString(ACCOUNT, "");
        return account == null ? "" : account.trim();
    }

    static boolean has(Context context) {
        String account = account(context);
        return !account.isEmpty() && file(context, account).isFile();
    }

    /** Returns {@code {account, password}} for the remembered sign-in, or {@code null}. */
    static String[] load(Context context) {
        String account = account(context);
        if (account.isEmpty()) return null;
        File source = file(context, account);
        if (!source.isFile()) return null;
        try {
            JSONObject saved = new JSONObject(new String(OfflineStore.loadEncryptedFile(source),
                    StandardCharsets.UTF_8));
            String stored = saved.optString("account", "").trim();
            String password = saved.optString("password", "");
            if (stored.isEmpty() || password.isEmpty()) return null;
            return new String[]{stored, password};
        } catch (Exception error) {
            // A rotated Keystore key or a damaged file simply means the fields start empty.
            clear(context);
            return null;
        }
    }

    static void save(Context context, String account, String password) throws Exception {
        String name = account == null ? "" : account.trim();
        if (name.isEmpty() || password == null || password.isEmpty()) {
            clear(context);
            return;
        }
        removeAll(context);
        JSONObject value = new JSONObject().put("account", name).put("password", password);
        OfflineStore.saveEncryptedFile(file(context, name),
                value.toString().getBytes(StandardCharsets.UTF_8));
        prefs(context).edit().putString(ACCOUNT, name).apply();
    }

    static void clear(Context context) {
        removeAll(context);
        prefs(context).edit().clear().apply();
    }

    private static void removeAll(Context context) {
        File directory = context.getNoBackupFilesDir();
        File[] files = directory == null ? null : directory.listFiles(
                (dir, name) -> name.startsWith(PREFIX) && name.endsWith(".bin"));
        if (files == null) return;
        for (File file : files) {
            try {
                Files.deleteIfExists(file.toPath());
            } catch (Exception error) {
                android.util.Log.w("NativeCredentialStore", "Could not remove a stored sign-in", error);
            }
        }
    }

    private static File file(Context context, String account) {
        return new File(context.getNoBackupFilesDir(), PREFIX + digest(account) + ".bin");
    }

    /** Hashes the account so a file name never reveals the mailbox or user name. */
    private static String digest(String account) {
        try {
            byte[] hash = MessageDigest.getInstance("SHA-256")
                    .digest(account.trim().toLowerCase(Locale.ROOT).getBytes(StandardCharsets.UTF_8));
            StringBuilder text = new StringBuilder(hash.length * 2);
            for (byte value : hash) text.append(String.format(Locale.ROOT, "%02x", value));
            return text.toString();
        } catch (Exception error) {
            throw new IllegalStateException("无法生成账号摘要", error);
        }
    }
}
