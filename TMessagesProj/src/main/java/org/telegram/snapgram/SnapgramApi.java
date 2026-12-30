package org.telegram.snapgram;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicReference;

/**
 * Supabase client for Snapgram. Pure Java on purpose: no Android imports, so the
 * protocol can be exercised against a mock server without a device.
 *
 * <p>Callbacks fire on a single background thread; the UI layer is responsible
 * for hopping to the main thread.
 */
public final class SnapgramApi {

    public interface Callback<T> {
        void onSuccess(T value);
        void onError(String message);
    }

    public static final class Profile {
        public final String id;
        public final String email;
        public final String displayName;
        public final String number;
        public final String handle;

        Profile(String id, String email, String displayName, String number, String handle) {
            this.id = id;
            this.email = email;
            this.displayName = displayName;
            this.number = number;
            this.handle = handle;
        }

        static Profile from(JSONObject o) {
            return new Profile(
                    o.optString("id"),
                    o.optString("email"),
                    o.optString("display_name"),
                    o.optString("number"),
                    o.optString("handle"));
        }

        static Profile from(JSONObject row, String email) {
            return new Profile(
                    row.optString("id"),
                    email == null ? "" : email,
                    row.optString("display_name"),
                    row.optString("number"),
                    row.optString("handle"));
        }
    }

    private static final class Response {
        final int code;
        final String body;

        Response(int code, String body) {
            this.code = code;
            this.body = body;
        }
    }

    private final String baseUrl;
    private final String anonKey;
    private final ExecutorService executor = Executors.newSingleThreadExecutor(r -> {
        Thread t = new Thread(r, "snapgram-api");
        t.setDaemon(true);
        return t;
    });

    private final AtomicReference<String> accessToken = new AtomicReference<>();
    private final AtomicReference<String> refreshToken = new AtomicReference<>();

    public SnapgramApi(String baseUrl, String anonKey) {
        String trimmed = baseUrl == null ? "" : baseUrl.trim();
        while (trimmed.endsWith("/")) {
            trimmed = trimmed.substring(0, trimmed.length() - 1);
        }
        this.baseUrl = trimmed;
        this.anonKey = anonKey == null ? "" : anonKey.trim();
    }

    public boolean isConfigured() {
        return baseUrl.startsWith("http") && !anonKey.isEmpty();
    }

    public void setSession(String access, String refresh) {
        accessToken.set(access);
        refreshToken.set(refresh);
    }

    public String getAccessToken() {
        return accessToken.get();
    }

    public String getRefreshToken() {
        return refreshToken.get();
    }

    public void shutdown() {
        executor.shutdownNow();
    }

    // ------------------------------------------------------------------ auth

    public void signUp(String email, String password, String displayName, Callback<Profile> cb) {
        executor.execute(() -> {
            try {
                JSONObject body = new JSONObject();
                body.put("email", email);
                body.put("password", password);
                JSONObject data = new JSONObject();
                data.put("display_name", displayName == null ? "" : displayName);
                body.put("data", data);

                Response r = send("POST", "/auth/v1/signup", body.toString(), false);
                if (r.code >= 400) {
                    cb.onError(errorMessage(r));
                    return;
                }
                JSONObject json = new JSONObject(r.body);
                String access = json.optString("access_token", "");
                if (access.isEmpty()) {
                    cb.onError("Confirm your email, then sign in.");
                    return;
                }
                accessToken.set(access);
                refreshToken.set(json.optString("refresh_token", ""));
                String uid = json.optJSONObject("user") != null
                        ? json.optJSONObject("user").optString("id")
                        : "";
                loadProfile(uid, email, cb);
            } catch (Exception e) {
                cb.onError(friendly(e));
            }
        });
    }

    public void signIn(String email, String password, Callback<Profile> cb) {
        executor.execute(() -> {
            try {
                JSONObject body = new JSONObject();
                body.put("email", email);
                body.put("password", password);
                Response r = send("POST", "/auth/v1/token?grant_type=password", body.toString(), false);
                if (r.code >= 400) {
                    cb.onError(errorMessage(r));
                    return;
                }
                JSONObject json = new JSONObject(r.body);
                accessToken.set(json.optString("access_token", ""));
                refreshToken.set(json.optString("refresh_token", ""));
                String uid = json.optJSONObject("user") != null
                        ? json.optJSONObject("user").optString("id")
                        : "";
                loadProfile(uid, email, cb);
            } catch (Exception e) {
                cb.onError(friendly(e));
            }
        });
    }

    /** Restores a stored session and returns the profile behind it. */
    public void restore(Callback<Profile> cb) {
        executor.execute(() -> {
            try {
                String refresh = refreshToken.get();
                if (refresh == null || refresh.isEmpty()) {
                    cb.onError("No session");
                    return;
                }
                if (!refreshSession()) {
                    cb.onError("Session expired");
                    return;
                }
                loadProfile("", "", cb);
            } catch (Exception e) {
                cb.onError(friendly(e));
            }
        });
    }

    private boolean refreshSession() throws IOException, JSONException {
        JSONObject body = new JSONObject();
        body.put("refresh_token", refreshToken.get());
        Response r = send("POST", "/auth/v1/token?grant_type=refresh_token", body.toString(), false);
        if (r.code >= 400) {
            return false;
        }
        JSONObject json = new JSONObject(r.body);
        accessToken.set(json.optString("access_token", ""));
        refreshToken.set(json.optString("refresh_token", refreshToken.get()));
        return true;
    }

    private void loadProfile(String uid, String email, Callback<Profile> cb) throws IOException, JSONException {
        String filter = uid == null || uid.isEmpty()
                ? "id=not.is.null"
                : "id=eq." + URLEncoder.encode(uid, "UTF-8");
        Response r = send("GET", "/rest/v1/profiles?select=id,display_name,number,handle&" + filter + "&limit=1", null, true);
        if (r.code == 401) {
            if (!refreshSession()) {
                cb.onError("Session expired");
                return;
            }
            r = send("GET", "/rest/v1/profiles?select=id,display_name,number,handle&" + filter + "&limit=1", null, true);
        }
        if (r.code >= 400) {
            cb.onError(errorMessage(r));
            return;
        }
        JSONArray rows = new JSONArray(r.body);
        if (rows.length() == 0) {
            cb.onError("No Snapgram profile for this account");
            return;
        }
        cb.onSuccess(Profile.from(rows.getJSONObject(0), email));
    }

    // ----------------------------------------------------------------- chats

    public void openChat(String number, Callback<String> cb) {
        executor.execute(() -> {
            try {
                JSONObject body = new JSONObject();
                body.put("p_number", number);
                Response r = send("POST", "/rest/v1/rpc/snapgram_open_chat", body.toString(), true);
                if (r.code >= 400) {
                    cb.onError(errorMessage(r));
                    return;
                }
                String raw = r.body.trim();
                if (raw.startsWith("\"")) {
                    raw = new JSONObject("{\"v\":" + raw + "}").getString("v");
                }
                cb.onSuccess(raw);
            } catch (Exception e) {
                cb.onError(friendly(e));
            }
        });
    }

    public void listChats(Callback<JSONArray> cb) {
        executor.execute(() -> {
            try {
                Response r = send("GET",
                        "/rest/v1/chat_list?select=*&order=last_at.desc.nullslast", null, true);
                if (r.code >= 400) {
                    cb.onError(errorMessage(r));
                    return;
                }
                cb.onSuccess(new JSONArray(r.body));
            } catch (Exception e) {
                cb.onError(friendly(e));
            }
        });
    }

    public void listMessages(String chatId, Callback<JSONArray> cb) {
        executor.execute(() -> {
            try {
                Response r = send("GET",
                        "/rest/v1/messages?select=*&chat_id=eq." + URLEncoder.encode(chatId, "UTF-8")
                                + "&order=created_at.asc&limit=200", null, true);
                if (r.code >= 400) {
                    cb.onError(errorMessage(r));
                    return;
                }
                cb.onSuccess(new JSONArray(r.body));
            } catch (Exception e) {
                cb.onError(friendly(e));
            }
        });
    }

    /** Messages newer than {@code sinceIso}; empty string means "everything". */
    public void messagesSince(String chatId, String sinceIso, Callback<JSONArray> cb) {
        executor.execute(() -> {
            try {
                String path = "/rest/v1/messages?select=*&chat_id=eq."
                        + URLEncoder.encode(chatId, "UTF-8")
                        + (sinceIso == null || sinceIso.isEmpty()
                        ? "&order=created_at.asc&limit=200"
                        : "&created_at=gt." + URLEncoder.encode(sinceIso, "UTF-8") + "&order=created_at.asc");
                Response r = send("GET", path, null, true);
                if (r.code >= 400) {
                    cb.onError(errorMessage(r));
                    return;
                }
                cb.onSuccess(new JSONArray(r.body));
            } catch (Exception e) {
                cb.onError(friendly(e));
            }
        });
    }

    public void sendMessage(String chatId, String senderId, String text, Callback<JSONObject> cb) {
        executor.execute(() -> {
            try {
                JSONObject body = new JSONObject();
                body.put("chat_id", chatId);
                body.put("sender_id", senderId);
                body.put("body", text);
                Response r = send("POST", "/rest/v1/messages", body.toString(), true,
                        "Prefer", "return=representation");
                if (r.code >= 400) {
                    cb.onError(errorMessage(r));
                    return;
                }
                JSONArray rows = new JSONArray(r.body);
                cb.onSuccess(rows.length() > 0 ? rows.getJSONObject(0) : new JSONObject());
            } catch (Exception e) {
                cb.onError(friendly(e));
            }
        });
    }

    // ---------------------------------------------------------------- http

    private Response send(String method, String path, String body, boolean auth) throws IOException {
        return send(method, path, body, auth, null, null);
    }

    private Response send(String method, String path, String body, boolean auth,
                          String extraHeader, String extraValue) throws IOException {
        HttpURLConnection conn = (HttpURLConnection) new URL(baseUrl + path).openConnection();
        conn.setRequestMethod(method);
        conn.setConnectTimeout(15000);
        conn.setReadTimeout(20000);
        conn.setRequestProperty("apikey", anonKey);
        conn.setRequestProperty("Content-Type", "application/json");
        conn.setRequestProperty("Accept", "application/json");
        if (auth) {
            String token = accessToken.get();
            conn.setRequestProperty("Authorization", "Bearer " + (token == null ? anonKey : token));
        }
        if (extraHeader != null) {
            conn.setRequestProperty(extraHeader, extraValue);
        }
        if (body != null) {
            conn.setDoOutput(true);
            try (OutputStream out = conn.getOutputStream()) {
                out.write(body.getBytes(StandardCharsets.UTF_8));
            }
        }
        int code = conn.getResponseCode();
        InputStream stream = code >= 400 ? conn.getErrorStream() : conn.getInputStream();
        StringBuilder sb = new StringBuilder();
        if (stream != null) {
            try (BufferedReader reader = new BufferedReader(
                    new InputStreamReader(stream, StandardCharsets.UTF_8))) {
                char[] buf = new char[4096];
                int read;
                while ((read = reader.read(buf)) != -1) {
                    sb.append(buf, 0, read);
                }
            }
        }
        conn.disconnect();
        return new Response(code, sb.toString());
    }

    private static String errorMessage(Response r) {
        try {
            JSONObject json = new JSONObject(r.body);
            String message = json.optString("msg", "");
            if (message.isEmpty()) {
                message = json.optString("message", "");
            }
            if (message.isEmpty()) {
                message = json.optString("error_description", "");
            }
            if (!message.isEmpty()) {
                return message;
            }
        } catch (Exception ignored) {
        }
        return "Snapgram server error (" + r.code + ")";
    }

    private static String friendly(Exception e) {
        String message = e.getMessage();
        return message == null || message.isEmpty() ? "Network error" : message;
    }
}
