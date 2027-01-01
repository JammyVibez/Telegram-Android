package org.telegram.ui;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.graphics.Typeface;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;
import org.telegram.snapgram.SnapgramApi;
import org.telegram.snapgram.SnapgramConfig;
import org.telegram.snapgram.SnapgramRealtime;
import org.telegram.snapgram.SnapgramSession;

import java.util.HashSet;
import java.util.Set;

/** One-to-one conversation rendered from the Snapgram backend. */
public class SnapgramChatActivity extends Activity implements SnapgramRealtime.Listener {

    private static final String EXTRA_CHAT = "snapgram_chat_id";
    private static final String EXTRA_TITLE = "snapgram_chat_title";
    private static final long RECONNECT_DELAY_MS = 5000;

    private final Handler handler = new Handler(Looper.getMainLooper());
    private final Set<String> rendered = new HashSet<>();
    private SnapgramApi api;
    private SnapgramRealtime realtime;
    private LinearLayout messages;
    private ScrollView scroll;
    private EditText composer;
    private String chatId;
    private String lastCreatedAt = "";

    public static void start(Context context, String chatId, String title) {
        Intent intent = new Intent(context, SnapgramChatActivity.class);
        intent.putExtra(EXTRA_CHAT, chatId);
        intent.putExtra(EXTRA_TITLE, title);
        context.startActivity(intent);
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        chatId = getIntent().getStringExtra(EXTRA_CHAT);
        api = SnapgramSession.api(this);
        setContentView(build(getIntent().getStringExtra(EXTRA_TITLE)));
        loadHistory();
        connect();
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        handler.removeCallbacksAndMessages(null);
        if (realtime != null) {
            realtime.stop();
            realtime = null;
        }
    }

    private View build(String title) {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(SnapgramUi.BG);

        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.HORIZONTAL);
        header.setGravity(Gravity.CENTER_VERTICAL);
        header.setPadding(SnapgramUi.dp(this, 12), SnapgramUi.dp(this, 22),
                SnapgramUi.dp(this, 16), SnapgramUi.dp(this, 14));
        header.setBackgroundColor(SnapgramUi.BG);

        TextView back = SnapgramUi.text(this, "‹", 30, SnapgramUi.TEXT);
        back.setGravity(Gravity.CENTER);
        back.setPadding(SnapgramUi.dp(this, 8), 0, SnapgramUi.dp(this, 12), SnapgramUi.dp(this, 4));
        back.setOnClickListener(view -> finish());
        header.addView(back);

        LinearLayout titles = new LinearLayout(this);
        titles.setOrientation(LinearLayout.VERTICAL);
        TextView name = SnapgramUi.text(this,
                TextUtils.isEmpty(title) ? "Chat" : title, 17, SnapgramUi.TEXT);
        name.setTypeface(Typeface.DEFAULT_BOLD);
        titles.addView(name);
        TextView sub = SnapgramUi.text(this, "Encrypted · Snapgram", 12, SnapgramUi.MUTED);
        sub.setPadding(0, SnapgramUi.dp(this, 2), 0, 0);
        titles.addView(sub);
        header.addView(titles);
        root.addView(header);

        View divider = new View(this);
        divider.setBackgroundColor(SnapgramUi.LINE);
        root.addView(divider, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 1));

        messages = new LinearLayout(this);
        messages.setOrientation(LinearLayout.VERTICAL);
        messages.setPadding(SnapgramUi.dp(this, 16), SnapgramUi.dp(this, 14),
                SnapgramUi.dp(this, 16), SnapgramUi.dp(this, 14));
        scroll = new ScrollView(this);
        scroll.addView(messages);
        root.addView(scroll, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

        LinearLayout compose = new LinearLayout(this);
        compose.setOrientation(LinearLayout.HORIZONTAL);
        compose.setGravity(Gravity.CENTER_VERTICAL);
        compose.setPadding(SnapgramUi.dp(this, 16), SnapgramUi.dp(this, 10),
                SnapgramUi.dp(this, 16), SnapgramUi.dp(this, 20));

        composer = new EditText(this);
        composer.setHint("Message…");
        composer.setHintTextColor(0xFF7A7A7A);
        composer.setTextColor(SnapgramUi.TEXT);
        composer.setTextSize(15);
        composer.setBackground(SnapgramUi.outlined(this, SnapgramUi.SURFACE, 18));
        composer.setPadding(SnapgramUi.dp(this, 16), SnapgramUi.dp(this, 10),
                SnapgramUi.dp(this, 16), SnapgramUi.dp(this, 10));
        LinearLayout.LayoutParams fieldParams = new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        fieldParams.rightMargin = SnapgramUi.dp(this, 10);
        compose.addView(composer, fieldParams);

        TextView send = SnapgramUi.button(this, "↑");
        send.setTextSize(18);
        send.setPadding(SnapgramUi.dp(this, 12), SnapgramUi.dp(this, 10),
                SnapgramUi.dp(this, 12), SnapgramUi.dp(this, 10));
        send.setOnClickListener(view -> sendMessage());
        compose.addView(send);
        root.addView(compose);
        return root;
    }

    private void loadHistory() {
        api.listMessages(chatId, new SnapgramApi.Callback<JSONArray>() {
            @Override
            public void onSuccess(JSONArray rows) {
                handler.post(() -> {
                    for (int i = 0; i < rows.length(); i++) {
                        append(rows.optJSONObject(i));
                    }
                });
            }

            @Override
            public void onError(String message) {
                handler.post(() -> appendSystem(message));
            }
        });
    }

    private void connect() {
        String baseUrl = SnapgramConfig.url(this);
        String anonKey = SnapgramConfig.anonKey(this);
        if (!SnapgramConfig.isConfigured(this) || TextUtils.isEmpty(api.getAccessToken())) {
            return;
        }
        realtime = new SnapgramRealtime(baseUrl, anonKey, api.getAccessToken(), chatId);
        realtime.start(this);
    }

    @Override
    public void onRecord(JSONObject row) {
        handler.post(() -> append(row));
    }

    @Override
    public void onState(String state) {
    }

    @Override
    public void onError(String message) {
        handler.post(() -> {
            appendSystem("Live updates paused, reconnecting.");
            handler.removeCallbacks(reconnect);
            handler.postDelayed(reconnect, RECONNECT_DELAY_MS);
        });
    }

    private final Runnable reconnect = () -> {
        if (realtime != null) {
            realtime.stop();
            realtime = null;
        }
        connect();
    };

    private void sendMessage() {
        final String body = composer.getText().toString().trim();
        if (body.isEmpty()) {
            return;
        }
        composer.setText("");
        api.sendMessage(chatId, SnapgramSession.userId(this), body,
                new SnapgramApi.Callback<JSONObject>() {
                    @Override
                    public void onSuccess(JSONObject row) {
                        handler.post(() -> append(row));
                    }

                    @Override
                    public void onError(String message) {
                        handler.post(() -> {
                            composer.setText(body);
                            appendSystem(message);
                        });
                    }
                });
    }

    private void append(JSONObject row) {
        if (row == null) {
            return;
        }
        String id = row.optString("id");
        if (!TextUtils.isEmpty(id) && !rendered.add(id)) {
            return;
        }
        String createdAt = row.optString("created_at");
        if (!TextUtils.isEmpty(createdAt) && createdAt.compareTo(lastCreatedAt) > 0) {
            lastCreatedAt = createdAt;
        }
        boolean mine = TextUtils.equals(row.optString("sender_id"), SnapgramSession.userId(this));
        addBubble(row.optString("body"), mine);
    }

    private void addBubble(String body, boolean mine) {
        TextView bubble = SnapgramUi.text(this,
                TextUtils.isEmpty(body) ? "…" : body, 15,
                mine ? SnapgramUi.ON_ACCENT : SnapgramUi.TEXT);
        bubble.setBackground(SnapgramUi.round(this,
                mine ? SnapgramUi.ACCENT : SnapgramUi.SURFACE_2, 16));
        bubble.setPadding(SnapgramUi.dp(this, 14), SnapgramUi.dp(this, 10),
                SnapgramUi.dp(this, 14), SnapgramUi.dp(this, 10));

        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(mine ? Gravity.END : Gravity.START);
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        params.bottomMargin = SnapgramUi.dp(this, 8);
        row.addView(bubble, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        messages.addView(row, params);
        scroll.post(() -> scroll.fullScroll(View.FOCUS_DOWN));
    }

    private void appendSystem(String message) {
        if (TextUtils.isEmpty(message)) {
            return;
        }
        TextView note = SnapgramUi.text(this, message, 12, SnapgramUi.MUTED);
        note.setGravity(Gravity.CENTER);
        note.setPadding(0, SnapgramUi.dp(this, 6), 0, SnapgramUi.dp(this, 6));
        messages.addView(note);
    }
}
