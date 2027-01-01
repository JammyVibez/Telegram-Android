package org.telegram.ui;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Typeface;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.InputType;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.inputmethod.EditorInfo;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;
import org.telegram.snapgram.SnapgramApi;
import org.telegram.snapgram.SnapgramSession;

/**
 * The app's landing surface after signup: identity, chat list from the
 * Snapgram backend, and a way to start a conversation by number.
 */
public class SnapgramHomeActivity extends Activity {

    private final Handler handler = new Handler(Looper.getMainLooper());
    private SnapgramApi api;
    private LinearLayout list;
    private TextView status;
    private EditText numberField;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        api = SnapgramSession.api(this);
        setContentView(build());
    }

    @Override
    protected void onResume() {
        super.onResume();
        loadChats();
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        handler.removeCallbacksAndMessages(null);
    }

    private View build() {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(SnapgramUi.BG);
        int pad = SnapgramUi.dp(this, 20);
        root.setPadding(pad, SnapgramUi.dp(this, 28), pad, pad);

        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.HORIZONTAL);
        header.setGravity(Gravity.CENTER_VERTICAL);

        TextView wordmark = SnapgramUi.text(this, "Snapgram", 22, SnapgramUi.TEXT);
        wordmark.setTypeface(Typeface.DEFAULT_BOLD);
        header.addView(wordmark, new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        TextView number = SnapgramUi.text(this, SnapgramSession.number(this), 13, SnapgramUi.MUTED);
        number.setBackground(SnapgramUi.outlined(this, SnapgramUi.SURFACE, 10));
        number.setPadding(SnapgramUi.dp(this, 10), SnapgramUi.dp(this, 6),
                SnapgramUi.dp(this, 10), SnapgramUi.dp(this, 6));
        header.addView(number);
        root.addView(header);

        String handle = SnapgramSession.handle(this);
        TextView subtitle = SnapgramUi.text(this,
                TextUtils.isEmpty(handle) ? "You are live on Snapgram" : "@" + handle,
                13, SnapgramUi.MUTED);
        subtitle.setPadding(0, SnapgramUi.dp(this, 8), 0, SnapgramUi.dp(this, 22));
        root.addView(subtitle);

        LinearLayout composer = new LinearLayout(this);
        composer.setOrientation(LinearLayout.HORIZONTAL);
        composer.setGravity(Gravity.CENTER_VERTICAL);

        numberField = new EditText(this);
        numberField.setHint("Snapgram Number, e.g. SG 4821 7390");
        numberField.setHintTextColor(0xFF7A7A7A);
        numberField.setTextColor(SnapgramUi.TEXT);
        numberField.setTextSize(15);
        numberField.setSingleLine(true);
        numberField.setInputType(InputType.TYPE_CLASS_TEXT);
        numberField.setBackground(SnapgramUi.outlined(this, SnapgramUi.SURFACE, 14));
        numberField.setPadding(SnapgramUi.dp(this, 14), SnapgramUi.dp(this, 10),
                SnapgramUi.dp(this, 14), SnapgramUi.dp(this, 10));
        numberField.setImeOptions(EditorInfo.IME_ACTION_GO);
        numberField.setOnEditorActionListener((view, actionId, event) -> {
            if (actionId == EditorInfo.IME_ACTION_GO) {
                startChat(numberField.getText().toString());
                return true;
            }
            return false;
        });
        LinearLayout.LayoutParams fieldParams = new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        fieldParams.rightMargin = SnapgramUi.dp(this, 10);
        composer.addView(numberField, fieldParams);

        TextView start = SnapgramUi.button(this, "Start");
        start.setOnClickListener(view -> startChat(numberField.getText().toString()));
        composer.addView(start);

        TextView nearby = SnapgramUi.button(this, "People nearby");
        nearby.setOnClickListener(view ->
                startActivity(new Intent(this, SnapgramNearbyActivity.class)));
        LinearLayout.LayoutParams nearbyParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        nearbyParams.topMargin = SnapgramUi.dp(this, 12);
        root.addView(nearby, nearbyParams);
        root.addView(composer);

        status = SnapgramUi.text(this, "", 13, SnapgramUi.MUTED);
        status.setPadding(0, SnapgramUi.dp(this, 12), 0, 0);
        root.addView(status);

        TextView label = SnapgramUi.text(this, "CHATS", 11, SnapgramUi.MUTED);
        label.setLetterSpacing(0.12f);
        label.setPadding(0, SnapgramUi.dp(this, 24), 0, SnapgramUi.dp(this, 10));
        root.addView(label);

        list = new LinearLayout(this);
        list.setOrientation(LinearLayout.VERTICAL);
        ScrollView scroll = new ScrollView(this);
        scroll.addView(list);
        root.addView(scroll, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

        TextView signOut = SnapgramUi.text(this, "Sign out", 13, SnapgramUi.MUTED);
        signOut.setPadding(0, SnapgramUi.dp(this, 18), 0, 0);
        signOut.setOnClickListener(view -> {
            SnapgramSession.clear(this);
            startActivity(new Intent(this, SnapgramSignupActivity.class));
            finish();
        });
        root.addView(signOut);
        return root;
    }

    private void loadChats() {
        if (!api.isConfigured()) {
            showStatus("Backend not configured, set SnapgramConfig first.");
            return;
        }
        api.listChats(new SnapgramApi.Callback<JSONArray>() {
            @Override
            public void onSuccess(JSONArray rows) {
                handler.post(() -> renderChats(rows));
            }

            @Override
            public void onError(String message) {
                handler.post(() -> showStatus(message));
            }
        });
    }

    private void renderChats(JSONArray rows) {
        list.removeAllViews();
        if (rows == null || rows.length() == 0) {
            showStatus("No chats yet. Enter a Snapgram Number to start one.");
            return;
        }
        status.setText("");
        for (int i = 0; i < rows.length(); i++) {
            JSONObject row = rows.optJSONObject(i);
            if (row == null) {
                continue;
            }
            String chatId = row.optString("id");
            String peer = row.optString("peer_name");
            String peerNumber = row.optString("peer_number");
            String title = TextUtils.isEmpty(peer) ? row.optString("title") : peer;
            if (TextUtils.isEmpty(title)) {
                title = peerNumber;
            }
            String preview = row.optString("last_body");
            if (TextUtils.isEmpty(preview)) {
                preview = "Say hello";
            }
            list.addView(chatRow(chatId, title, preview));
        }
    }

    private View chatRow(String chatId, String title, String preview) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.VERTICAL);
        row.setBackground(SnapgramUi.round(this, SnapgramUi.SURFACE, 16));
        int pad = SnapgramUi.dp(this, 14);
        row.setPadding(pad, pad, pad, pad);
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        params.bottomMargin = SnapgramUi.dp(this, 10);
        row.setLayoutParams(params);

        TextView name = SnapgramUi.text(this, title, 15, SnapgramUi.TEXT);
        name.setTypeface(Typeface.DEFAULT_BOLD);
        row.addView(name);

        TextView last = SnapgramUi.text(this, preview, 13, SnapgramUi.MUTED);
        last.setMaxLines(1);
        last.setEllipsize(TextUtils.TruncateAt.END);
        last.setPadding(0, SnapgramUi.dp(this, 4), 0, 0);
        row.addView(last);

        row.setOnClickListener(view ->
                SnapgramChatActivity.start(this, chatId, title));
        return row;
    }

    private void startChat(String number) {
        String value = number == null ? "" : number.trim();
        if (value.isEmpty()) {
            showStatus("Enter a Snapgram Number first.");
            return;
        }
        showStatus("Looking up " + value + "…");
        api.openChat(value, new SnapgramApi.Callback<String>() {
            @Override
            public void onSuccess(String chatId) {
                handler.post(() -> {
                    showStatus("");
                    numberField.setText("");
                    SnapgramChatActivity.start(SnapgramHomeActivity.this, chatId, value);
                });
            }

            @Override
            public void onError(String message) {
                handler.post(() -> showStatus(message));
            }
        });
    }

    private void showStatus(String message) {
        status.setText(message);
    }
}
