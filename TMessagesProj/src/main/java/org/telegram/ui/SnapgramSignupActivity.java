package org.telegram.ui;

import android.content.Context;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.text.InputType;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.inputmethod.EditorInfo;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import org.telegram.snapgram.SnapgramApi;
import org.telegram.snapgram.SnapgramConfig;
import org.telegram.snapgram.SnapgramSession;

/**
 * Email-first onboarding. There is no SMS step: the address is the account,
 * and the Snapgram Number is generated from it.
 */
public class SnapgramSignupActivity extends android.app.Activity {

    private static final int COLOR_BG_TOP = 0xFF0B0714;
    private static final int COLOR_BG_BOTTOM = 0xFF1B0E2C;
    private static final int COLOR_VIOLET = 0xFF7C5CFF;
    private static final int COLOR_PINK = 0xFFFF4D8D;
    private static final int COLOR_TEXT = 0xFFF6F4FF;
    private static final int COLOR_MUTED = 0xFFA9A2C7;
    private static final int COLOR_FIELD = 0x14FFFFFF;
    private static final int COLOR_LINE = 0x2EFFFFFF;

    private EditText emailField;
    private EditText nameField;
    private EditText passwordField;
    private TextView submitButton;
    private boolean busy;
    private TextView errorView;
    private View formGroup;
    private View resultGroup;
    private TextView numberView;
    private TextView handleView;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().setStatusBarColor(COLOR_BG_TOP);
        getWindow().setNavigationBarColor(COLOR_BG_TOP);
        setContentView(buildContent());
    }

    private View buildContent() {
        FrameLayout root = new FrameLayout(this);
        GradientDrawable background = new GradientDrawable(
                GradientDrawable.Orientation.TL_BR,
                new int[]{COLOR_BG_TOP, COLOR_BG_BOTTOM});
        root.setBackground(background);

        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setVerticalScrollBarEnabled(false);

        LinearLayout column = new LinearLayout(this);
        column.setOrientation(LinearLayout.VERTICAL);
        column.setPadding(dp(26), dp(38), dp(26), dp(34));
        scroll.addView(column, new ScrollView.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        column.addView(buildBrand());
        column.addView(buildTitle());
        column.addView(buildSubtitle());
        column.addView(buildForm());
        column.addView(buildResult());

        root.addView(scroll, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        return root;
    }

    private View buildBrand() {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);

        TextView mark = new TextView(this);
        mark.setText("S");
        mark.setTextColor(Color.WHITE);
        mark.setTypeface(Typeface.DEFAULT_BOLD);
        mark.setTextSize(16);
        mark.setGravity(Gravity.CENTER);
        GradientDrawable markBg = new GradientDrawable(
                GradientDrawable.Orientation.TL_BR, new int[]{COLOR_VIOLET, COLOR_PINK});
        markBg.setCornerRadius(dp(11));
        mark.setBackground(markBg);
        row.addView(mark, new LinearLayout.LayoutParams(dp(34), dp(34)));

        TextView name = new TextView(this);
        name.setText("Snapgram");
        name.setTextColor(COLOR_TEXT);
        name.setTypeface(Typeface.DEFAULT_BOLD);
        name.setTextSize(18);
        LinearLayout.LayoutParams nameParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        nameParams.leftMargin = dp(11);
        row.addView(name, nameParams);

        LinearLayout.LayoutParams rowParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        rowParams.bottomMargin = dp(40);
        row.setLayoutParams(rowParams);
        return row;
    }

    private View buildTitle() {
        TextView title = new TextView(this);
        title.setText("Chat at the\nspeed of now.");
        title.setTextColor(COLOR_TEXT);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        title.setTextSize(34);
        title.setLineSpacing(dp(2), 1f);
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        params.bottomMargin = dp(12);
        title.setLayoutParams(params);
        return title;
    }

    private View buildSubtitle() {
        TextView subtitle = new TextView(this);
        subtitle.setText("Sign up with your email. We generate your Snapgram Number instantly \u2014 no SIM, no SMS.");
        subtitle.setTextColor(COLOR_MUTED);
        subtitle.setTextSize(15);
        subtitle.setLineSpacing(dp(3), 1f);
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        params.bottomMargin = dp(28);
        subtitle.setLayoutParams(params);
        return subtitle;
    }

    private View buildForm() {
        LinearLayout group = new LinearLayout(this);
        group.setOrientation(LinearLayout.VERTICAL);

        group.addView(fieldLabel("Email address"));
        emailField = field("you@example.com", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS);
        emailField.setImeOptions(EditorInfo.IME_ACTION_NEXT);
        group.addView(emailField);

        group.addView(fieldLabel("Display name"));
        nameField = field("Alex Rivera", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_WORDS);
        nameField.setImeOptions(EditorInfo.IME_ACTION_DONE);
        group.addView(nameField);

        if (SnapgramConfig.isConfigured(this)) {
            group.addView(fieldLabel("Password"));
            passwordField = field("At least 6 characters",
                    InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
            passwordField.setImeOptions(EditorInfo.IME_ACTION_DONE);
            group.addView(passwordField);
        }

        errorView = new TextView(this);
        errorView.setTextColor(0xFFFF8FA8);
        errorView.setTextSize(13);
        errorView.setVisibility(View.GONE);
        LinearLayout.LayoutParams errorParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        errorParams.topMargin = dp(12);
        group.addView(errorView, errorParams);

        TextView submit = new TextView(this);
        submit.setText("Create my Snapgram");
        submit.setTextColor(Color.WHITE);
        submit.setTypeface(Typeface.DEFAULT_BOLD);
        submit.setTextSize(16);
        submit.setGravity(Gravity.CENTER);
        GradientDrawable submitBg = new GradientDrawable(
                GradientDrawable.Orientation.LEFT_RIGHT, new int[]{COLOR_VIOLET, COLOR_PINK});
        submitBg.setCornerRadius(dp(26));
        submit.setBackground(submitBg);
        submit.setClickable(true);
        submit.setOnClickListener(v -> submit());
        submitButton = submit;
        LinearLayout.LayoutParams submitParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(52));
        submitParams.topMargin = dp(22);
        group.addView(submit, submitParams);

        TextView fine = new TextView(this);
        fine.setText("Your number is generated on this device and bound to your email.");
        fine.setTextColor(COLOR_MUTED);
        fine.setTextSize(12);
        fine.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams fineParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        fineParams.topMargin = dp(14);
        group.addView(fine, fineParams);

        formGroup = group;
        return group;
    }

    private View buildResult() {
        LinearLayout group = new LinearLayout(this);
        group.setOrientation(LinearLayout.VERTICAL);
        group.setGravity(Gravity.CENTER_HORIZONTAL);
        group.setVisibility(View.GONE);

        TextView caption = new TextView(this);
        caption.setText("YOU'RE IN");
        caption.setTextColor(0xFF4ED8A9);
        caption.setTypeface(Typeface.DEFAULT_BOLD);
        caption.setTextSize(12);
        caption.setLetterSpacing(0.12f);
        group.addView(caption);

        TextView label = new TextView(this);
        label.setText("Your Snapgram Number");
        label.setTextColor(COLOR_TEXT);
        label.setTypeface(Typeface.DEFAULT_BOLD);
        label.setTextSize(17);
        LinearLayout.LayoutParams labelParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        labelParams.topMargin = dp(10);
        group.addView(label, labelParams);

        numberView = new TextView(this);
        numberView.setTextColor(COLOR_TEXT);
        numberView.setTypeface(Typeface.DEFAULT_BOLD);
        numberView.setTextSize(38);
        numberView.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams numberParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        numberParams.topMargin = dp(8);
        group.addView(numberView, numberParams);

        handleView = new TextView(this);
        handleView.setTextColor(COLOR_MUTED);
        handleView.setTextSize(14);
        handleView.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams handleParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        handleParams.topMargin = dp(6);
        group.addView(handleView, handleParams);

        TextView done = new TextView(this);
        done.setText("Open Snapgram");
        done.setTextColor(Color.WHITE);
        done.setTypeface(Typeface.DEFAULT_BOLD);
        done.setTextSize(16);
        done.setGravity(Gravity.CENTER);
        GradientDrawable doneBg = new GradientDrawable(
                GradientDrawable.Orientation.LEFT_RIGHT, new int[]{COLOR_VIOLET, COLOR_PINK});
        doneBg.setCornerRadius(dp(26));
        done.setBackground(doneBg);
        done.setClickable(true);
        done.setOnClickListener(v -> finish());
        LinearLayout.LayoutParams doneParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(52));
        doneParams.topMargin = dp(30);
        group.addView(done, doneParams);

        resultGroup = group;
        return group;
    }

    private TextView fieldLabel(String text) {
        TextView label = new TextView(this);
        label.setText(text);
        label.setTextColor(COLOR_MUTED);
        label.setTextSize(13);
        label.setTypeface(Typeface.DEFAULT_BOLD);
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        params.topMargin = dp(14);
        params.bottomMargin = dp(7);
        label.setLayoutParams(params);
        return label;
    }

    private EditText field(String hint, int inputType) {
        EditText input = new EditText(this);
        input.setHint(hint);
        input.setHintTextColor(0xFF6F6890);
        input.setTextColor(COLOR_TEXT);
        input.setTextSize(15);
        input.setSingleLine(true);
        input.setInputType(inputType);
        input.setPadding(dp(16), dp(14), dp(16), dp(14));
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(COLOR_FIELD);
        bg.setCornerRadius(dp(14));
        bg.setStroke(dp(1), COLOR_LINE);
        input.setBackground(bg);
        input.setOnFocusChangeListener((v, hasFocus) -> {
            errorView.setVisibility(View.GONE);
        });
        return input;
    }

    private void submit() {
        if (busy) {
            return;
        }
        String email = emailField.getText().toString().trim();
        if (!SnapgramId.isValidEmail(email)) {
            showError("Enter a valid email, e.g. you@example.com");
            emailField.requestFocus();
            return;
        }
        final String name = nameField.getText().toString().trim();

        if (!SnapgramConfig.isConfigured(this)) {
            SnapgramId.save(this, email, name);
            showResult(SnapgramId.number(this),
                    TextUtils.isEmpty(name)
                            ? SnapgramId.handle(this)
                            : SnapgramId.handle(this) + "  \u00b7  " + email);
            return;
        }

        final String password = passwordField == null ? "" : passwordField.getText().toString();
        if (password.length() < 6) {
            showError("Choose a password with at least 6 characters");
            passwordField.requestFocus();
            return;
        }

        setBusy(true);
        final SnapgramApi api = SnapgramSession.api(this);
        api.signUp(email, password, name, new SnapgramApi.Callback<SnapgramApi.Profile>() {
            @Override
            public void onSuccess(SnapgramApi.Profile profile) {
                persist(api, profile);
            }

            @Override
            public void onError(String message) {
                // an existing account is not an error: sign in instead
                if (message != null && message.toLowerCase().contains("already")) {
                    api.signIn(email, password, new SnapgramApi.Callback<SnapgramApi.Profile>() {
                        @Override
                        public void onSuccess(SnapgramApi.Profile profile) {
                            persist(api, profile);
                        }

                        @Override
                        public void onError(String signInError) {
                            runOnUiThread(() -> {
                                setBusy(false);
                                showError(signInError);
                            });
                        }
                    });
                    return;
                }
                runOnUiThread(() -> {
                    setBusy(false);
                    showError(message);
                });
            }
        });
    }

    private void persist(SnapgramApi api, SnapgramApi.Profile profile) {
        runOnUiThread(() -> {
            setBusy(false);
            SnapgramSession.saveTokens(this, api.getAccessToken(), api.getRefreshToken());
            SnapgramSession.saveProfile(this, profile);
            SnapgramId.save(this, profile.email, profile.displayName);
            showResult(profile.number, profile.handle + "  \u00b7  " + profile.email);
        });
    }

    private void showResult(String number, String subtitle) {
        numberView.setText(number);
        handleView.setText(subtitle);
        formGroup.setVisibility(View.GONE);
        resultGroup.setVisibility(View.VISIBLE);
    }

    private void showError(String message) {
        errorView.setText(message == null || message.isEmpty() ? "Something went wrong" : message);
        errorView.setVisibility(View.VISIBLE);
    }

    private void setBusy(boolean value) {
        busy = value;
        if (submitButton != null) {
            submitButton.setText(value ? "Creating your account\u2026" : "Create my Snapgram");
            submitButton.setAlpha(value ? 0.6f : 1f);
        }
    }

    private int dp(float value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    public static void start(Context context) {
        context.startActivity(new android.content.Intent(context, SnapgramSignupActivity.class));
    }
}
