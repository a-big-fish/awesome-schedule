package xyz.hunaochufang.awesomeinterview;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;

import java.io.File;
import java.io.FileNotFoundException;
import java.util.List;

/** Gives the system installer read access to a single verified APK. */
public final class UpdateApkProvider extends ContentProvider {
    static final String CONTENT_TYPE = "application/vnd.android.package-archive";

    static File directory(Context context) {
        return new File(context.getCacheDir(), "android-updates");
    }

    static Uri uri(Context context, File apk) {
        return new Uri.Builder().scheme("content").authority(context.getPackageName() + ".update")
                .appendPath(apk.getName()).build();
    }

    @Override public boolean onCreate() { return true; }
    @Override public String getType(Uri uri) { return CONTENT_TYPE; }

    @Override public ParcelFileDescriptor openFile(Uri uri, String mode) throws FileNotFoundException {
        File apk = find(uri);
        if (!"r".equals(mode) || apk == null) throw new FileNotFoundException();
        return ParcelFileDescriptor.open(apk, ParcelFileDescriptor.MODE_READ_ONLY);
    }

    @Override public Cursor query(Uri uri, String[] projection, String selection,
                                  String[] selectionArgs, String order) {
        File apk = find(uri);
        if (apk == null) return null;
        String[] columns = projection == null
                ? new String[]{OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE} : projection;
        MatrixCursor cursor = new MatrixCursor(columns, 1);
        MatrixCursor.RowBuilder row = cursor.newRow();
        for (String column : columns) {
            Object value = null;
            if (OpenableColumns.DISPLAY_NAME.equals(column)) value = "AwesomeSchedule.apk";
            if (OpenableColumns.SIZE.equals(column)) value = apk.length();
            row.add(value);
        }
        return cursor;
    }

    private File find(Uri uri) {
        List<String> segments = uri.getPathSegments();
        if (segments.size() != 1 || !segments.get(0).matches("[a-f0-9]{64}\\.apk")) return null;
        File apk = new File(directory(getContext()), segments.get(0));
        return apk.isFile() ? apk : null;
    }

    @Override public Uri insert(Uri uri, ContentValues values) { throw new UnsupportedOperationException(); }
    @Override public int delete(Uri uri, String s, String[] args) { throw new UnsupportedOperationException(); }
    @Override public int update(Uri uri, ContentValues values, String s, String[] args) {
        throw new UnsupportedOperationException();
    }
}
