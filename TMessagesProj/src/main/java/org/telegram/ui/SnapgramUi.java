package org.telegram.ui;

import android.content.Context;
import android.graphics.drawable.GradientDrawable;
import android.util.TypedValue;
import android.widget.TextView;

/** Shared black-and-white surfaces for the Snapgram screens. */
final class SnapgramUi {

    static final int BG = 0xFF000000;
    static final int SURFACE = 0xFF101010;
    static final int SURFACE_2 = 0xFF171717;
    static final int TEXT = 0xFFFFFFFF;
    static final int MUTED = 0xFFA6A6A6;
    static final int LINE = 0x2EFFFFFF;
    static final int ACCENT = 0xFFFFFFFF;
    static final int ON_ACCENT = 0xFF000000;

    private SnapgramUi() {
    }

    static int dp(Context context, float value) {
        return Math.round(TypedValue.applyDimension(
                TypedValue.COMPLEX_UNIT_DIP, value, context.getResources().getDisplayMetrics()));
    }

    static GradientDrawable round(Context context, int color, float radiusDp) {
        GradientDrawable drawable = new GradientDrawable();
        drawable.setColor(color);
        drawable.setCornerRadius(dp(context, radiusDp));
        return drawable;
    }

    static GradientDrawable outlined(Context context, int color, float radiusDp) {
        GradientDrawable drawable = round(context, color, radiusDp);
        drawable.setStroke(dp(context, 1), LINE);
        return drawable;
    }

    static TextView text(Context context, String value, float sizeSp, int color) {
        TextView view = new TextView(context);
        view.setText(value);
        view.setTextSize(sizeSp);
        view.setTextColor(color);
        view.setIncludeFontPadding(false);
        return view;
    }

    static TextView button(Context context, String label) {
        TextView view = text(context, label, 14, ON_ACCENT);
        view.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        view.setGravity(android.view.Gravity.CENTER);
        view.setBackground(round(context, ACCENT, 14));
        view.setPadding(dp(context, 16), dp(context, 12), dp(context, 16), dp(context, 12));
        return view;
    }
}
