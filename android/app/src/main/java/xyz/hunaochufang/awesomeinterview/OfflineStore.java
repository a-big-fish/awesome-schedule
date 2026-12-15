package xyz.hunaochufang.awesomeinterview;

import android.content.Context;
import android.content.SharedPreferences;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;

import org.json.JSONObject;
import org.json.JSONArray;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.security.KeyStore;
import java.util.Arrays;

import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/** Encrypted, owner-scoped snapshot and pending operations on this device. */
final class OfflineStore {
    private static final String KEY_ALIAS = "awesome_interview_snapshot_v1";
    private static final String FILE_NAME = "private_snapshot.bin";
    private static final String RESUME_FILE = "private_resume.bin";
    private static final String PREFS = "offline_state";

    private OfflineStore() { }

    static SharedPreferences prefs(Context context) {
        return context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    private static File file(Context context) {
        return new File(context.getFilesDir(), FILE_NAME);
    }

    private static synchronized SecretKey key() throws Exception {
        KeyStore store = KeyStore.getInstance("AndroidKeyStore");
        store.load(null);
        if (store.containsAlias(KEY_ALIAS)) {
            return (SecretKey) store.getKey(KEY_ALIAS, null);
        }
        KeyGenerator generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore");
        generator.init(new KeyGenParameterSpec.Builder(KEY_ALIAS,
                KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256)
                .build());
        return generator.generateKey();
    }

    static void save(Context context, JSONObject snapshot) throws Exception {
        String userId = snapshot.getString("user_id");
        String previous = prefs(context).getString("user_id", null);
        if (previous != null && !previous.equals(userId)) clear(context);
        saveEncrypted(file(context), snapshot.toString().getBytes(StandardCharsets.UTF_8));
        prefs(context).edit().putString("user_id", userId)
                .putString("synced_at", snapshot.getString("server_time")).apply();
        AgendaWidget.refresh(context);
    }

    static JSONObject load(Context context) throws Exception {
        JSONObject snapshot = new JSONObject(new String(loadEncrypted(file(context)), StandardCharsets.UTF_8));
        if (!snapshot.getString("user_id").equals(prefs(context).getString("user_id", null))) {
            throw new IllegalStateException("账号与缓存不匹配");
        }
        return snapshot;
    }

    /** True when this device holds a snapshot for the last signed-in account. Never throws. */
    static boolean hasData(Context context) {
        try {
            return file(context).isFile() && prefs(context).contains("user_id");
        } catch (RuntimeException error) {
            return false;
        }
    }

    static void clear(Context context) {
        NativeBaguStore.clearAll(context, prefs(context).getString("user_id", ""));
        File cached = file(context);
        if (cached.exists() && !cached.delete()) throw new IllegalStateException("无法清除本地缓存");
        clearResume(context);
        prefs(context).edit().clear().apply();
        AgendaWidget.refresh(context);
    }

    /** Lightweight owner-scoped flags backing the account panel's confirmed/failed sync states. */
    static boolean syncFlag(Context context, String key) {
        return prefs(context).getBoolean(key, false);
    }

    static void setSyncFlag(Context context, String key, boolean value) {
        prefs(context).edit().putBoolean(key, value).apply();
    }

    static void saveResume(Context context, byte[] content) throws Exception {
        saveEncrypted(new File(context.getFilesDir(), RESUME_FILE), content);
    }

    static byte[] loadResume(Context context) throws Exception {
        return loadEncrypted(new File(context.getFilesDir(), RESUME_FILE));
    }

    private static File baguFile(Context context, String owner, boolean queue) {
        String id = java.util.UUID.fromString(owner).toString();
        return new File(context.getNoBackupFilesDir(), (queue ? "bagu-favorites-" : "bagu-cache-") + id + ".bin");
    }

    static JSONObject loadBagu(Context context, String owner, boolean queue) throws Exception {
        File stored = baguFile(context, owner, queue);
        return !stored.isFile() ? new JSONObject()
                : new JSONObject(new String(loadEncrypted(stored), StandardCharsets.UTF_8));
    }

    static void saveBagu(Context context, String owner, boolean queue, JSONObject state) throws Exception {
        File stored = baguFile(context, owner, queue);
        if (queue && state.length() == 0) Files.deleteIfExists(stored.toPath());
        else saveEncrypted(stored, state.toString().getBytes(StandardCharsets.UTF_8));
    }

    static void clearBaguCache(Context context, String owner) throws java.io.IOException {
        if (!owner.isEmpty()) Files.deleteIfExists(baguFile(context, owner, false).toPath());
    }

    static void clearBaguQueue(Context context, String owner) throws java.io.IOException {
        if (!owner.isEmpty()) Files.deleteIfExists(baguFile(context, owner, true).toPath());
    }

    private static File personalGlmFile(Context context, String owner) {
        if (owner == null || owner.isEmpty()) return null;
        try {
            return new File(context.getNoBackupFilesDir(), "schedule-glm-" + java.util.UUID.fromString(owner) + ".bin");
        } catch (IllegalArgumentException error) {
            return null;
        }
    }

    static boolean hasPersonalGlmKey(Context context, String owner) {
        File file = personalGlmFile(context, owner);
        return file != null && file.isFile();
    }

    static synchronized String loadPersonalGlmKey(Context context, String owner) throws Exception {
        File file = personalGlmFile(context, owner);
        return file == null || !file.isFile() ? "" : new String(loadEncrypted(file), StandardCharsets.UTF_8);
    }

    static synchronized void savePersonalGlmKey(Context context, String owner, String value) throws Exception {
        File file = personalGlmFile(context, owner);
        if (file == null) throw new IllegalArgumentException("需要当前账号");
        saveEncrypted(file, value.getBytes(StandardCharsets.UTF_8));
    }

    static synchronized void removePersonalGlmKey(Context context, String owner) throws java.io.IOException {
        File file = personalGlmFile(context, owner);
        if (file != null) Files.deleteIfExists(file.toPath());
    }

    static void clearResume(Context context) {
        File cached = new File(context.getFilesDir(), RESUME_FILE);
        if (cached.exists() && !cached.delete()) throw new IllegalStateException("无法清除简历缓存");
    }

    private static File experienceDraftDirectory(Context context, String owner) {
        return new File(context.getNoBackupFilesDir(), "experience-drafts/" + java.util.UUID.fromString(owner));
    }

    static JSONArray loadExperienceDrafts(Context context, String owner) throws Exception {
        JSONArray drafts = new JSONArray();
        File[] files = experienceDraftDirectory(context, owner).listFiles((dir, name) -> name.endsWith(".bin"));
        if (files != null) for (File draft : files) {
            try {
                drafts.put(new JSONObject(new String(loadEncrypted(draft), StandardCharsets.UTF_8)));
            } catch (Exception error) {
                android.util.Log.w("ExperienceDrafts", "Could not read one local draft", error);
            }
        }
        return drafts;
    }

    static void saveExperienceDraft(Context context, String owner, String id, JSONObject value) throws Exception {
        File directory = experienceDraftDirectory(context, owner);
        File destination = new File(directory, java.util.UUID.fromString(id) + ".bin");
        if (value == null) {
            Files.deleteIfExists(destination.toPath());
            return;
        }
        Files.createDirectories(directory.toPath());
        saveEncrypted(destination, value.toString().getBytes(StandardCharsets.UTF_8));
    }

    /** Reuses the same Keystore key for other device-only secrets, such as a remembered password. */
    static void saveEncryptedFile(File destination, byte[] content) throws Exception {
        saveEncrypted(destination, content);
    }

    static byte[] loadEncryptedFile(File source) throws Exception {
        return loadEncrypted(source);
    }

    private static void saveEncrypted(File destination, byte[] content) throws Exception {
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.ENCRYPT_MODE, key());
        byte[] nonce = cipher.getIV();
        byte[] encrypted = cipher.doFinal(content);
        File temporary = new File(destination.getParentFile(), destination.getName() + ".tmp");
        try {
            try (var stream = new java.io.FileOutputStream(temporary)) {
                stream.write(nonce);
                stream.write(encrypted);
                stream.getFD().sync();
            }
            Files.move(temporary.toPath(), destination.toPath(),
                    StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
        } finally {
            Files.deleteIfExists(temporary.toPath());
        }
    }

    private static byte[] loadEncrypted(File source) throws Exception {
        byte[] input = Files.readAllBytes(source.toPath());
        if (input.length < 29) throw new IllegalStateException("缓存不完整");
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.DECRYPT_MODE, key(), new GCMParameterSpec(128, Arrays.copyOf(input, 12)));
        return cipher.doFinal(input, 12, input.length - 12);
    }
}
