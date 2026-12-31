package org.telegram.snapgram;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.BufferedInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.net.URI;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;
import java.util.Base64;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;

import javax.net.ssl.SSLSocketFactory;

/**
 * Live message stream for one chat, spoken straight to Supabase Realtime
 * (Phoenix channels over RFC 6455). No third-party WebSocket dependency: the
 * handshake and frame codec are implemented here so the app keeps its existing
 * networking stack untouched.
 *
 * <p>If the socket cannot be established the caller can fall back to
 * {@link SnapgramApi#messagesSince} polling, which returns the same records.
 */
public final class SnapgramRealtime {

    public interface Listener {
        void onRecord(JSONObject row);

        void onState(String state);

        void onError(String message);
    }

    private static final int OP_CONT = 0x0;
    private static final int OP_TEXT = 0x1;
    private static final int OP_BINARY = 0x2;
    private static final int OP_CLOSE = 0x8;
    private static final int OP_PING = 0x9;
    private static final int OP_PONG = 0xA;

    private final String baseUrl;
    private final String anonKey;
    private final String accessToken;
    private final String chatId;

    private volatile boolean running;
    private Socket socket;
    private OutputStream out;
    private InputStream in;
    private Thread reader;
    private ScheduledExecutorService heartbeat;
    private volatile int ref = 1;

    public SnapgramRealtime(String baseUrl, String anonKey, String accessToken, String chatId) {
        String trimmed = baseUrl == null ? "" : baseUrl.trim();
        while (trimmed.endsWith("/")) {
            trimmed = trimmed.substring(0, trimmed.length() - 1);
        }
        this.baseUrl = trimmed;
        this.anonKey = anonKey == null ? "" : anonKey;
        this.accessToken = accessToken == null ? "" : accessToken;
        this.chatId = chatId == null ? "" : chatId;
    }

    public void start(Listener listener) {
        if (running) {
            return;
        }
        running = true;
        reader = new Thread(() -> run(listener), "snapgram-realtime");
        reader.setDaemon(true);
        reader.start();
    }

    public void stop() {
        running = false;
        if (heartbeat != null) {
            heartbeat.shutdownNow();
            heartbeat = null;
        }
        closeQuietly();
    }

    // -------------------------------------------------------------- socket

    private void run(Listener listener) {
        try {
            listener.onState("connecting");
            URI uri = URI.create(baseUrl);
            boolean secure = "https".equalsIgnoreCase(uri.getScheme()) || "wss".equalsIgnoreCase(uri.getScheme());
            String host = uri.getHost();
            int port = uri.getPort() > 0 ? uri.getPort() : (secure ? 443 : 80);

            socket = secure
                    ? SSLSocketFactory.getDefault().createSocket()
                    : new Socket();
            socket.connect(new InetSocketAddress(host, port), 15000);
            socket.setSoTimeout(0);
            out = socket.getOutputStream();
            in = new BufferedInputStream(socket.getInputStream());

            handshake(host, port, secure, uri.getPath());
            listener.onState("open");
            join();
            startHeartbeat();

            readLoop(listener);
            listener.onState("closed");
        } catch (Exception e) {
            if (running) {
                listener.onError(e.getMessage() == null ? "realtime failed" : e.getMessage());
            }
        } finally {
            running = false;
            closeQuietly();
        }
    }

    private void handshake(String host, int port, boolean secure, String basePath) throws IOException {
        String path = (basePath == null || basePath.isEmpty() ? "" : basePath)
                + "/realtime/v1/websocket?apikey=" + URLEncoder.encode(anonKey, "UTF-8")
                + "&vsn=1.0.0";
        byte[] nonce = new byte[16];
        new SecureRandom().nextBytes(nonce);
        String key = Base64.getEncoder().encodeToString(nonce);

        String hostHeader = (secure && port == 443) || (!secure && port == 80) ? host : host + ":" + port;
        String request = "GET " + path + " HTTP/1.1\r\n"
                + "Host: " + hostHeader + "\r\n"
                + "Upgrade: websocket\r\n"
                + "Connection: Upgrade\r\n"
                + "Sec-WebSocket-Key: " + key + "\r\n"
                + "Sec-WebSocket-Version: 13\r\n"
                + (accessToken.isEmpty() ? "" : "Authorization: Bearer " + accessToken + "\r\n")
                + "\r\n";
        out.write(request.getBytes(StandardCharsets.UTF_8));
        out.flush();

        StringBuilder head = new StringBuilder();
        int b;
        while ((b = in.read()) != -1) {
            head.append((char) b);
            if (head.length() >= 4 && head.substring(head.length() - 4).equals("\r\n\r\n")) {
                break;
            }
        }
        if (!head.toString().startsWith("HTTP/1.1 101")) {
            throw new IOException("realtime handshake rejected: "
                    + head.toString().split("\r\n")[0]);
        }
    }

    private void join() throws IOException, JSONException {
        JSONObject payload = new JSONObject();
        JSONObject config = new JSONObject();
        JSONArray changes = new JSONArray();
        JSONObject change = new JSONObject();
        change.put("event", "INSERT");
        change.put("schema", "public");
        change.put("table", "messages");
        change.put("filter", "chat_id=eq." + chatId);
        changes.put(change);
        config.put("postgres_changes", changes);
        payload.put("config", config);

        JSONObject join = new JSONObject();
        join.put("topic", "realtime:public:messages");
        join.put("event", "phx_join");
        join.put("payload", payload);
        join.put("ref", String.valueOf(ref++));
        writeText(join.toString());
    }

    private void startHeartbeat() {
        heartbeat = Executors.newSingleThreadScheduledExecutor(r -> {
            Thread t = new Thread(r, "snapgram-heartbeat");
            t.setDaemon(true);
            return t;
        });
        heartbeat.scheduleAtFixedRate(() -> {
            try {
                JSONObject beat = new JSONObject();
                beat.put("topic", "phoenix");
                beat.put("event", "heartbeat");
                beat.put("payload", new JSONObject());
                beat.put("ref", String.valueOf(ref++));
                writeText(beat.toString());
            } catch (Exception ignored) {
            }
        }, 25, 25, TimeUnit.SECONDS);
    }

    private void readLoop(Listener listener) throws IOException {
        while (running) {
            Frame frame = readFrame();
            if (frame == null) {
                return;
            }
            if (frame.opcode == OP_CLOSE) {
                return;
            }
            if (frame.opcode == OP_PING) {
                writeFrame(OP_PONG, frame.payload);
                continue;
            }
            if (frame.opcode == OP_PONG) {
                continue;
            }
            if (frame.opcode != OP_TEXT) {
                continue;
            }
            String text = new String(frame.payload, StandardCharsets.UTF_8);
            if (text.isEmpty()) {
                continue;
            }
            JSONObject event;
            try {
                event = new JSONObject(text);
            } catch (Exception e) {
                continue;
            }
            String kind = event.optString("event");
            if ("postgres_changes".equals(kind)) {
                JSONObject record = event.optJSONObject("payload") != null
                        ? event.optJSONObject("payload").optJSONObject("data") : null;
                JSONObject row = record == null ? null : record.optJSONObject("record");
                if (row != null) {
                    listener.onRecord(row);
                }
            } else if ("phx_reply".equals(kind)) {
                JSONObject reply = event.optJSONObject("payload");
                String status = reply == null ? "" : reply.optString("status");
                if ("error".equals(status)) {
                    listener.onError("realtime join failed");
                }
            }
        }
    }

    // --------------------------------------------------------------- frames

    private static final class Frame {
        final int opcode;
        final byte[] payload;

        Frame(int opcode, byte[] payload) {
            this.opcode = opcode;
            this.payload = payload;
        }
    }

    private void writeText(String text) throws IOException {
        writeFrame(OP_TEXT, text.getBytes(StandardCharsets.UTF_8));
    }

    private synchronized void writeFrame(int opcode, byte[] payload) throws IOException {
        ByteArrayOutputStream buffer = new ByteArrayOutputStream();
        buffer.write(0x80 | opcode);
        int length = payload.length;
        if (length < 126) {
            buffer.write(0x80 | length);
        } else if (length < 65536) {
            buffer.write(0x80 | 126);
            buffer.write((length >> 8) & 0xFF);
            buffer.write(length & 0xFF);
        } else {
            buffer.write(0x80 | 127);
            for (int i = 7; i >= 0; i--) {
                buffer.write((int) (((long) length >> (8 * i)) & 0xFF));
            }
        }
        byte[] mask = new byte[4];
        new SecureRandom().nextBytes(mask);
        buffer.write(mask, 0, 4);
        byte[] masked = new byte[length];
        for (int i = 0; i < length; i++) {
            masked[i] = (byte) (payload[i] ^ mask[i % 4]);
        }
        buffer.write(masked, 0, length);
        out.write(buffer.toByteArray());
        out.flush();
    }

    private Frame readFrame() throws IOException {
        int b0 = in.read();
        if (b0 < 0) {
            return null;
        }
        int b1 = in.read();
        if (b1 < 0) {
            return null;
        }
        int opcode = b0 & 0x0F;
        boolean masked = (b1 & 0x80) != 0;
        long length = b1 & 0x7F;
        if (length == 126) {
            length = ((long) in.read() << 8) | in.read();
        } else if (length == 127) {
            length = 0;
            for (int i = 0; i < 8; i++) {
                length = (length << 8) | in.read();
            }
        }
        byte[] mask = new byte[4];
        if (masked) {
            readFully(mask);
        }
        byte[] payload = new byte[(int) length];
        readFully(payload);
        if (masked) {
            for (int i = 0; i < payload.length; i++) {
                payload[i] = (byte) (payload[i] ^ mask[i % 4]);
            }
        }
        return new Frame(opcode, payload);
    }

    private void readFully(byte[] target) throws IOException {
        int offset = 0;
        while (offset < target.length) {
            int read = in.read(target, offset, target.length - offset);
            if (read < 0) {
                throw new IOException("realtime stream closed");
            }
            offset += read;
        }
    }

    private void closeQuietly() {
        try {
            if (out != null) {
                writeFrame(OP_CLOSE, new byte[0]);
            }
        } catch (Exception ignored) {
        }
        try {
            if (socket != null) {
                socket.close();
            }
        } catch (Exception ignored) {
        }
        socket = null;
        out = null;
        in = null;
    }
}
