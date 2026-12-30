package org.telegram.snapgram;

import android.content.Context;
import android.content.SharedPreferences;

/**
 * Tokens and the last known profile. Kept out of the Telegram account store on
 * purpose: a Snapgram session is a Supabase JWT, not an MTProto auth key.
 */
public final class SnapgramSession {

    private static final String PREFS = "snapgram_session";
    private static final String KEY_ACCESS = "access";
    private static final String KEY_REFRESH = "refresh";
    private static final String KEY_ID = "id";
    private static final String KEY_EMAIL = "email";
    private static final String KEY_NAME = "name";
    private static final String KEY_NUMBER = "number";
    private static final String KEY_HANDLE = "handle";

    private SnapgramSession() {
    }

    public static void saveTokens(Context context, String access, String refresh) {
        prefs(context).edit()
                .putString(KEY_ACCESS, access)
                .putString(KEY_REFRESH, refresh)
                .apply();
    }

    public static void saveProfile(Context context, SnapgramApi.Profile profile) {
        prefs(context).edit()
                .putString(KEY_ID, profile.id)
                .putString(KEY_EMAIL, profile.email)
                .putString(KEY_NAME, profile.displayName)
                .putString(KEY_NUMBER, profile.number)
                .putString(KEY_HANDLE, profile.handle)
                .apply();
    }

    public static boolean hasSession(Context context) {
        String refresh = prefs(context).getString(KEY_REFRESH, "");
        return refresh != null && !refresh.isEmpty();
    }

    public static String accessToken(Context context) {
        return prefs(context).getString(KEY_ACCESS, "");
    }

    public static String refreshToken(Context context) {
        return prefs(context).getString(KEY_REFRESH, "");
    }

    public static String userId(Context context) {
        return prefs(context).getString(KEY_ID, "");
    }

    public static String number(Context context) {
        return prefs(context).getString(KEY_NUMBER, "");
    }

    public static String handle(Context context) {
        return prefs(context).getString(KEY_HANDLE, "");
    }

    public static String displayName(Context context) {
        return prefs(context).getString(KEY_NAME, "");
    }

    /** A client already carrying the stored tokens. */
    public static SnapgramApi api(Context context) {
        SnapgramApi api = SnapgramConfig.api(context);
        api.setSession(accessToken(context), refreshToken(context));
        return api;
    }

    public static void clear(Context context) {
        prefs(context).edit().clear().apply();
    }

    private static SharedPreferences prefs(Context context) {
        return context.getApplicationContext().getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }
}
