package org.telegram.snapgram;

import android.content.Context;
import android.content.SharedPreferences;

import org.telegram.messenger.BuildVars;

/**
 * Where the Snapgram backend lives. Values ship empty so a stock checkout still
 * works offline with locally derived numbers; set {@link BuildVars#SNAPGRAM_URL}
 * and {@link BuildVars#SNAPGRAM_ANON_KEY} (or call {@link #override} from a
 * debug screen) to talk to a real Supabase project.
 */
public final class SnapgramConfig {

    private static final String PREFS = "snapgram_config";
    private static final String KEY_URL = "url";
    private static final String KEY_ANON = "anon";

    private SnapgramConfig() {
    }

    public static String url(Context context) {
        String override = prefs(context).getString(KEY_URL, "");
        return override == null || override.isEmpty() ? BuildVars.SNAPGRAM_URL : override;
    }

    public static String anonKey(Context context) {
        String override = prefs(context).getString(KEY_ANON, "");
        return override == null || override.isEmpty() ? BuildVars.SNAPGRAM_ANON_KEY : override;
    }

    public static boolean isConfigured(Context context) {
        String url = url(context);
        return url != null && url.startsWith("http") && !anonKey(context).isEmpty();
    }

    public static void override(Context context, String url, String anonKey) {
        prefs(context).edit().putString(KEY_URL, url).putString(KEY_ANON, anonKey).apply();
    }

    public static SnapgramApi api(Context context) {
        return new SnapgramApi(url(context), anonKey(context));
    }

    private static SharedPreferences prefs(Context context) {
        return context.getApplicationContext().getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }
}
