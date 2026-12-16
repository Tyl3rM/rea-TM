package dev.tyler.research.mxidentity;

import android.content.Context;
import org.json.JSONObject;
import org.json.JSONArray;
import java.io.BufferedReader;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStreamReader;
import java.io.ByteArrayInputStream;
import java.io.RandomAccessFile;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.UUID;
import java.util.HashMap;
import java.util.Map;

/** Owns private message files and the append-only phone event log. */
final class CompanionChannel {
    private static final Object EVENT_LOCK = new Object();
    private final File directory;
    private String latestUserId;
    private String latestUserText = "No reply sent yet";
    private boolean unreadHistory;
    private final Map<String, String> procedureReplies = new HashMap<>();

    CompanionChannel(Context context) throws Exception {
        directory = context.getFilesDir();
        File events = new File(directory, "companion-events.jsonl");
        synchronized (EVENT_LOCK) {
          if (events.exists()) {
            byte[] raw = Files.readAllBytes(events.toPath());
            int complete = raw.length;
            while (complete > 0 && raw[complete - 1] != '\n') complete--;
            unreadHistory = complete != raw.length;
            try (BufferedReader in = new BufferedReader(new InputStreamReader(new ByteArrayInputStream(raw, 0, complete), StandardCharsets.UTF_8))) {
                String line;
                while ((line = in.readLine()) != null) {
                    if (line.isEmpty()) continue;
                    try {
                        JSONObject event = new JSONObject(line);
                        if ("user".equals(event.optString("source"))) {
                            latestUserId = event.getString("id"); latestUserText = event.getString("value");
                            rememberProcedureReply(event);
                        }
                    } catch (org.json.JSONException error) { unreadHistory = true; }
                }
            }
          }
        }
    }

    synchronized String emit(String kind, String value, String messageId, String source) throws Exception {
      synchronized (EVENT_LOCK) {
        String id = UUID.randomUUID().toString();
        JSONObject event = new JSONObject();
        event.put("id", id);
        event.put("at_ms", System.currentTimeMillis());
        event.put("kind", kind);
        event.put("value", value);
        event.put("message_id", messageId == null ? JSONObject.NULL : messageId);
        event.put("source", source);
        File events = new File(directory, "companion-events.jsonl");
        boolean needsDelimiter = false;
        if (events.exists() && events.length() > 0) {
            try (RandomAccessFile existing = new RandomAccessFile(events, "r")) {
                existing.seek(existing.length() - 1); needsDelimiter = existing.read() != '\n';
            }
        }
        try (FileOutputStream out = new FileOutputStream(events, true)) {
            // Retain an interrupted record verbatim; never merge the next reply into it.
            if (needsDelimiter) out.write('\n');
            out.write((event.toString() + "\n").getBytes(StandardCharsets.UTF_8));
        }
        if ("user".equals(source)) { latestUserId = id; latestUserText = value; rememberProcedureReply(event); }
        return id;
      }
    }
    synchronized String latestUserText() { return latestUserText; }
    synchronized boolean hasUserReply() { return latestUserId != null; }
    synchronized String procedureReply(String messageId) { return procedureReplies.get(messageId); }
    private void rememberProcedureReply(JSONObject event) throws Exception {
        if ("procedure_reply".equals(event.optString("kind")) && !event.isNull("message_id")) {
            String value = event.getString("value");
            if (!"Step completed".equals(value) && !"Please wait".equals(value)
                    && !"Cannot complete".equals(value) && !"Stop mapping".equals(value)) {
                throw new org.json.JSONException("Unknown procedure reply");
            }
            procedureReplies.put(event.getString("message_id"), value);
        }
    }
    synchronized boolean latestUserDelivered(JSONArray receivedUserIds) throws Exception {
        if (latestUserId == null || receivedUserIds == null) return false;
        for (int i = 0; i < receivedUserIds.length(); i++) if (latestUserId.equals(receivedUserIds.getString(i))) return true;
        return false;
    }
    boolean hasUnreadHistory() { return unreadHistory; }
    JSONObject inbox() throws Exception { return readJson("assistant-inbox.json"); }
    JSONObject link() throws Exception { return readJson("assistant-link.json"); }
    private JSONObject readJson(String name) throws Exception {
        File file = new File(directory, name);
        if (!file.exists()) return null;
        return new JSONObject(new String(Files.readAllBytes(file.toPath()), StandardCharsets.UTF_8));
    }
}
