package com.ccaof.examsimulator;

import android.content.Context;
import android.content.SharedPreferences;
import android.webkit.JavascriptInterface;

import org.json.JSONObject;

import java.util.Map;

/**
 * Backup copy of the simulator's saved data (keys starting with "ccaof.") in app-private
 * SharedPreferences. The web app keeps using localStorage as before and mirrors each save here,
 * so progress survives even if the WebView had not flushed localStorage when the app was
 * closed or the phone was restarted. Data never leaves the device (backup is disabled).
 *
 * Each key gets its own small preferences file so the once-per-second timer save only
 * rewrites the session file, not the results history.
 */
final class NativeStore {

    private static final String PREFIX = "ccaof.";
    private static final String INDEX_FILE = "ccaof_index";
    private final Context context;

    NativeStore(Context context) {
        this.context = context.getApplicationContext();
    }

    private static boolean valid(String key) {
        return key != null && key.startsWith(PREFIX) && key.length() <= 64
                && key.matches("[A-Za-z0-9._-]+");
    }

    private SharedPreferences fileFor(String key) {
        return context.getSharedPreferences("ccaof_" + key.replace('.', '_'), Context.MODE_PRIVATE);
    }

    private SharedPreferences index() {
        return context.getSharedPreferences(INDEX_FILE, Context.MODE_PRIVATE);
    }

    @JavascriptInterface
    public void setItem(String key, String value) {
        if (!valid(key)) return;
        if (value == null) {
            removeItem(key);
            return;
        }
        fileFor(key).edit().putString("v", value).apply();
        SharedPreferences idx = index();
        if (!idx.getBoolean(key, false)) idx.edit().putBoolean(key, true).apply();
    }

    @JavascriptInterface
    public void removeItem(String key) {
        if (!valid(key)) return;
        fileFor(key).edit().remove("v").apply();
        index().edit().remove(key).apply();
    }

    /** Returns {"ccaof.session.v1": "...json...", ...} for every saved key. */
    @JavascriptInterface
    public String getAll() {
        JSONObject out = new JSONObject();
        try {
            for (Map.Entry<String, ?> e : index().getAll().entrySet()) {
                String key = e.getKey();
                if (!valid(key)) continue;
                String v = fileFor(key).getString("v", null);
                if (v != null) out.put(key, v);
            }
        } catch (Exception ignored) {
            // return whatever was collected
        }
        return out.toString();
    }
}
