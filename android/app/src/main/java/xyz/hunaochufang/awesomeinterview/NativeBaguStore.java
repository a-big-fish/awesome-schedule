package xyz.hunaochufang.awesomeinterview;

import android.content.Context;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.Iterator;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.UUID;
import java.util.function.BooleanSupplier;

/** Owner-scoped card cache and durable favorite intents. The two files have independent lifetimes. */
final class NativeBaguStore {
    private static final int MAX_DECKS = 8;
    private static final int MAX_DECK_CARDS = 100;
    private static final int MAX_MARKS = 250;
    private static final int MAX_CACHE_CHARS = 900_000;
    private static final int MAX_PENDING = 1_000;
    static final int BATCH = 50;

    record PageRequest(String owner, String key, List<JSONObject> previous, BooleanSupplier current) {}
    record PageResult(JSONObject response, List<JSONObject> cards, Local local) {}

    record Local(JSONObject page, JSONObject marks, JSONObject pending) {
        boolean marked(JSONObject card) {
            String id = card.optString("card_id");
            JSONObject intent = pending.optJSONObject(id);
            if (intent != null) return intent.optBoolean("marked");
            JSONObject known = marks.optJSONObject(id);
            return known == null ? card.optBoolean("marked") : known.optBoolean("marked");
        }
    }

    private NativeBaguStore() {}

    static synchronized Local read(Context context, String owner, String deckKey) {
        JSONObject cache = load(context, owner, false);
        return new Local(object(cache, "decks").optJSONObject(deckKey), object(cache, "marks"),
                load(context, owner, true));
    }

    static synchronized void clearCache(Context context, String owner) {
        try { OfflineStore.clearBaguCache(context, owner); }
        catch (Exception error) { android.util.Log.w("NativeBaguStore", "Cannot clear card cache", error); }
    }

    /** Sign-out and full cache clears drop both the cached cards and the pending favorite intents. */
    static synchronized void clearAll(Context context, String owner) {
        clearCache(context, owner);
        try { OfflineStore.clearBaguQueue(context, owner); }
        catch (Exception error) { android.util.Log.w("NativeBaguStore", "Cannot clear favorite queue", error); }
    }

    static synchronized int pendingCount(Context context, String owner) {
        if (owner == null || owner.isEmpty()) return 0;
        try { return OfflineStore.loadBagu(context, owner, true).length(); }
        catch (Exception error) { return 0; }
    }

    static PageResult cachePage(Context context, PageRequest request, JSONObject page) {
        List<JSONObject> fresh = cards(page.optJSONArray("cards"));
        List<JSONObject> combined = new ArrayList<>(request.previous());
        LinkedHashSet<String> ids = new LinkedHashSet<>();
        for (JSONObject card : combined) ids.add(card.optString("card_id"));
        for (JSONObject card : fresh) if (ids.add(card.optString("card_id"))) combined.add(card);
        if (request.current().getAsBoolean()) {
            try { savePage(context, request.owner(), request.key(), combined, fresh); }
            catch (Exception ignored) { }
        }
        return new PageResult(page, fresh, read(context, request.owner(), request.key()));
    }

    static ArrayList<JSONObject> cards(JSONArray list) {
        ArrayList<JSONObject> result = new ArrayList<>();
        for (int i = 0; list != null && i < list.length(); i++) {
            JSONObject item = list.optJSONObject(i);
            if (item != null && !item.optString("card_id").isEmpty()) result.add(item);
        }
        return result;
    }

    private static synchronized void savePage(Context context, String owner, String deckKey,
                                              List<JSONObject> cards, List<JSONObject> fresh) throws Exception {
        if (owner.isEmpty()) return;
        JSONObject cache = load(context, owner, false);
        JSONObject decks = object(cache, "decks");
        JSONObject marks = object(cache, "marks");
        JSONArray saved = new JSONArray();
        for (int i = 0; i < cards.size() && i < MAX_DECK_CARDS; i++) saved.put(cards.get(i));
        replace(decks, deckKey, new JSONObject().put("cards", saved));
        for (JSONObject card : fresh) {
            String id = card.optString("card_id");
            if (!id.isEmpty()) recordMark(marks, id, card.optBoolean("marked"), card);
        }
        saveCache(context, owner, decks, marks);
    }

    static synchronized void setFavorite(Context context, String owner, JSONObject card, boolean marked) throws Exception {
        String id = card.getString("card_id");
        JSONObject pending = OfflineStore.loadBagu(context, owner, true);
        if (!pending.has(id) && pending.length() >= MAX_PENDING)
            throw new IllegalStateException("待同步收藏已满，请联网后再试");
        pending.put(id, new JSONObject().put("card_id", id).put("marked", marked)
                .put("version", UUID.randomUUID().toString()).put("card", smallCard(card)));
        OfflineStore.saveBagu(context, owner, true, pending);
    }

    static synchronized JSONArray batch(Context context, String owner) throws Exception {
        JSONObject pending = OfflineStore.loadBagu(context, owner, true);
        JSONArray result = new JSONArray();
        Iterator<String> ids = pending.keys();
        while (ids.hasNext() && result.length() < BATCH) result.put(pending.optJSONObject(ids.next()));
        return result;
    }

    static JSONArray wireBatch(JSONArray batch) throws JSONException {
        JSONArray changes = new JSONArray();
        for (int i = 0; i < batch.length(); i++) {
            JSONObject intent = batch.getJSONObject(i);
            changes.put(new JSONObject().put("card_id", intent.getString("card_id"))
                    .put("marked", intent.getBoolean("marked")));
        }
        return changes;
    }

    static synchronized boolean acknowledge(Context context, String owner, JSONArray sent, JSONObject reply)
            throws Exception {
        HashSet<String> applied = ids(reply.getJSONArray("applied"));
        HashSet<String> missing = ids(reply.getJSONArray("missing"));
        JSONObject cache = load(context, owner, false);
        JSONObject marks = object(cache, "marks");
        JSONObject pending = OfflineStore.loadBagu(context, owner, true);
        boolean progress = false;
        for (int i = 0; i < sent.length(); i++) {
            JSONObject change = sent.getJSONObject(i);
            String id = change.getString("card_id");
            JSONObject latest = pending.optJSONObject(id);
            if (latest == null || !latest.optString("version").equals(change.getString("version"))) continue;
            if (applied.contains(id)) recordMark(marks, id, change.getBoolean("marked"), change.optJSONObject("card"));
            else if (missing.contains(id)) recordMark(marks, id, false, null);
            else continue;
            pending.remove(id);
            progress = true;
        }
        if (progress) {
            saveCache(context, owner, object(cache, "decks"), marks);
            OfflineStore.saveBagu(context, owner, true, pending);
        }
        return progress;
    }

    static List<JSONObject> localFavorites(Local local, boolean includeKnown) {
        ArrayList<JSONObject> result = new ArrayList<>();
        JSONObject[] sources = includeKnown ? new JSONObject[]{local.pending(), local.marks()}
                : new JSONObject[]{local.pending()};
        for (JSONObject source : sources) {
            Iterator<String> ids = source.keys();
            while (ids.hasNext()) {
                JSONObject entry = source.optJSONObject(ids.next());
                JSONObject card = entry == null ? null : entry.optJSONObject("card");
                if (card != null && local.marked(card)) result.add(card);
            }
        }
        return result;
    }

    private static JSONObject smallCard(JSONObject card) throws JSONException {
        if (card.toString().length() <= 12_000) return card;
        JSONObject compact = new JSONObject();
        for (String key : new String[]{"card_id", "question", "category", "domain", "technology", "topic", "subtopic",
                "difficulty", "marked"})
            if (card.has(key)) compact.put(key, card.get(key));
        return compact;
    }

    private static void recordMark(JSONObject marks, String id, boolean marked, JSONObject card) throws JSONException {
        JSONObject entry = new JSONObject().put("marked", marked);
        if (marked && card != null) entry.put("card", smallCard(card));
        replace(marks, id, entry);
    }

    private static void saveCache(Context context, String owner, JSONObject decks, JSONObject marks) throws Exception {
        JSONObject cache = new JSONObject().put("decks", decks).put("marks", marks);
        while (decks.length() > MAX_DECKS) removeFirst(decks);
        while (marks.length() > MAX_MARKS) removeFirst(marks);
        while (cache.toString().length() > MAX_CACHE_CHARS) {
            if (decks.length() > 1 || marks.length() == 0) removeFirst(decks);
            else removeFirst(marks);
        }
        OfflineStore.saveBagu(context, owner, false, cache);
    }

    private static JSONObject load(Context context, String owner, boolean queue) {
        if (!owner.isEmpty()) try { return OfflineStore.loadBagu(context, owner, queue); }
        catch (Exception ignored) { }
        return new JSONObject();
    }

    private static JSONObject object(JSONObject parent, String key) {
        JSONObject child = parent.optJSONObject(key);
        return child == null ? new JSONObject() : child;
    }

    private static void replace(JSONObject object, String key, JSONObject value) throws JSONException {
        object.remove(key);
        object.put(key, value);
    }

    private static void removeFirst(JSONObject object) {
        Iterator<String> keys = object.keys();
        if (keys.hasNext()) object.remove(keys.next());
    }

    private static HashSet<String> ids(JSONArray array) {
        HashSet<String> ids = new HashSet<>();
        for (int i = 0; i < array.length(); i++) ids.add(array.optString(i));
        return ids;
    }
}
