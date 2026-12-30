package org.telegram.ui;

import android.content.Context;
import android.content.SharedPreferences;

import java.util.Locale;

/**
 * Snapgram identity: an email address is the only thing we ask for, and the in-app
 * number is derived from it, so the same email always maps to the same number.
 */
public final class SnapgramId {

    private static final String PREFS = "snapgram";
    private static final String KEY_EMAIL = "email";
    private static final String KEY_NAME = "name";
    private static final String KEY_NUMBER = "number";
    private static final String KEY_HANDLE = "handle";

    private SnapgramId() {
    }

    public static boolean isValidEmail(String value) {
        if (value == null) {
            return false;
        }
        String email = value.trim();
        int at = email.indexOf('@');
        int dot = email.lastIndexOf('.');
        return at > 0 && dot > at + 1 && dot < email.length() - 1 && email.indexOf(' ') < 0;
    }

    public static String numberFor(String email) {
        String normalized = email == null ? "" : email.trim().toLowerCase(Locale.US);
        int first = fnv1a(normalized, 0x811c9dc5);
        int second = fnv1a(normalized, 0x9e3779b9);
        int third = fnv1a("sg:" + normalized, 0x811c9dc5);
        long blockA = Integer.toUnsignedLong(first) % 9000L;
        long blockB = Integer.toUnsignedLong(second ^ third) % 9000L;
        return String.format(Locale.US, "%04d %04d", 1000 + blockA, 1000 + blockB);
    }

    public static String handleFor(String name, String email, String number) {
        String base = slug(name);
        if (base.isEmpty()) {
            base = slug(email == null ? "" : email.substring(0, Math.max(0, email.indexOf('@'))));
        }
        if (base.isEmpty()) {
            base = "you";
        }
        if (base.length() > 14) {
            base = base.substring(0, 14);
        }
        String suffix = number.length() >= 4 ? number.substring(number.length() - 4) : number;
        return "@" + base + "." + suffix;
    }

    public static boolean hasProfile(Context context) {
        return prefs(context).getString(KEY_NUMBER, null) != null;
    }

    public static void save(Context context, String email, String name) {
        String number = numberFor(email);
        prefs(context).edit()
                .putString(KEY_EMAIL, email.trim().toLowerCase(Locale.US))
                .putString(KEY_NAME, name == null ? "" : name.trim())
                .putString(KEY_NUMBER, number)
                .putString(KEY_HANDLE, handleFor(name, email, number))
                .apply();
    }

    public static String number(Context context) {
        return prefs(context).getString(KEY_NUMBER, null);
    }

    public static String handle(Context context) {
        return prefs(context).getString(KEY_HANDLE, null);
    }

    public static String email(Context context) {
        return prefs(context).getString(KEY_EMAIL, null);
    }

    public static void clear(Context context) {
        prefs(context).edit().clear().apply();
    }

    private static SharedPreferences prefs(Context context) {
        return context.getApplicationContext().getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    private static String slug(String value) {
        if (value == null) {
            return "";
        }
        String cleaned = value.toLowerCase(Locale.US).replaceAll("[^a-z0-9]+", ".");
        int start = 0;
        int end = cleaned.length();
        while (start < end && cleaned.charAt(start) == '.') {
            start++;
        }
        while (end > start && cleaned.charAt(end - 1) == '.') {
            end--;
        }
        return cleaned.substring(start, end);
    }

    private static int fnv1a(String value, int seed) {
        int hash = seed;
        for (int i = 0; i < value.length(); i++) {
            hash ^= value.charAt(i);
            hash *= 0x01000193;
        }
        return hash;
    }
}
