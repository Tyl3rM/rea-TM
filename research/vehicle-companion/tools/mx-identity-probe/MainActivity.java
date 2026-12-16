package dev.tyler.research.mxidentity;

import android.Manifest;
import android.app.Activity;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothManager;
import android.bluetooth.BluetoothSocket;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.Typeface;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.text.Editable;
import android.text.TextWatcher;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import org.json.JSONObject;
import org.json.JSONArray;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.UUID;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.ScheduledFuture;
import java.util.concurrent.TimeUnit;

/** Parked research companion. Messages are data; only fixed identity queries can run. */
public final class MainActivity extends Activity {
    private static final String[] QUERIES = {"ATI", "STDI", "STI", "STIX", "STMFR"};
    private static final UUID SPP = UUID.fromString("00001101-0000-1000-8000-00805f9b34fb");
    private static final int WHITE = Color.rgb(237, 243, 252);
    private static final int MUTED = Color.rgb(167, 187, 210);
    private final Handler main = new Handler(Looper.getMainLooper());
    private CompanionChannel channel;
    private TextView instruction, linkState, replyState, probeState, details;
    private EditText note;
    private Button start, stop;
    private String messageId, displayedReply, lastChannelError;
    private JSONArray receivedUserIds;
    private long lastHeartbeat, heartbeatObservedAt, initialHeartbeatAge;
    private boolean foreground, destroyed;
    private ProbeSession active;
    private final Runnable poll = new Runnable() {
        @Override public void run() {
            if (!foreground) return;
            refreshMessages();
            main.postDelayed(this, 1000);
        }
    };

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        getWindow().setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Color.rgb(12, 23, 39));
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        LinearLayout body = new LinearLayout(this);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(dp(18), dp(12), dp(18), dp(24));
        scroll.addView(body); root.addView(scroll); setContentView(root);
        root.setOnApplyWindowInsetsListener((view, insets) -> {
            int top = Build.VERSION.SDK_INT >= 30 ? insets.getInsets(WindowInsets.Type.systemBars()).top : insets.getSystemWindowInsetTop();
            int bottom = Build.VERSION.SDK_INT >= 30 ? insets.getInsets(WindowInsets.Type.systemBars()).bottom : insets.getSystemWindowInsetBottom();
            view.setPadding(0, top, 0, bottom); return insets;
        });
        root.requestApplyInsets();
        text(body, "Car Debug Companion", 26, WHITE).setTypeface(null, Typeface.BOLD);
        text(body, "Parked research session · wireless laptop link", 14, MUTED);
        linkState = text(body, "Waiting for a laptop check", 14, MUTED);
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(dp(14), dp(12), dp(14), dp(12));
        card.setBackgroundColor(Color.rgb(25, 45, 68));
        LinearLayout.LayoutParams cp = new LinearLayout.LayoutParams(-1, -2);
        cp.setMargins(0, dp(12), 0, dp(12)); body.addView(card, cp);
        text(card, "FROM LAPTOP", 12, MUTED);
        instruction = text(card, "Waiting for an instruction. You can send a status below.", 20, WHITE);
        instruction.setTextIsSelectable(true);
        probeState = text(body, "Adapter: no active connection", 17, WHITE);
        text(body, "Report what you see", 18, WHITE).setTypeface(null, Typeface.BOLD);
        row(body, "Blue: flashing fast", "Blue: flashing slow");
        row(body, "Blue: solid", "No lights / power off");
        row(body, "Power cycled", "Ready / done");
        replyState = text(body, "No reply sent yet", 14, MUTED);
        note = new EditText(this);
        note.setTextColor(WHITE); note.setHintTextColor(MUTED); note.setTextSize(17);
        note.setHint("Message or question for the laptop"); note.setMinLines(1); note.setMaxLines(4);
        note.setText(getPreferences(0).getString("draft_note", ""));
        note.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence value, int start, int count, int after) { }
            @Override public void onTextChanged(CharSequence value, int start, int before, int count) {
                getPreferences(0).edit().putString("draft_note", value.toString()).apply();
            }
            @Override public void afterTextChanged(Editable value) { }
        });
        body.addView(note, new LinearLayout.LayoutParams(-1, -2));
        Button send = button("Send message"); body.addView(send);
        send.setOnClickListener(v -> {
            String value = note.getText().toString();
            if (!value.trim().isEmpty() && report("user_note", value)) note.setText("");
        });
        text(body, "Adapter identity only", 18, WHITE).setTypeface(null, Typeface.BOLD);
        LinearLayout actions = horizontal(body);
        start = button("Read identity"); stop = button("Stop test");
        actions.addView(start, equal()); actions.addView(stop, equal()); stop.setEnabled(false);
        start.setOnClickListener(v -> startProbe());
        stop.setOnClickListener(v -> {
            if (active != null) {
                active.cancel(); probeState.setText("Stopping test and disconnecting…"); stop.setEnabled(false);
            }
        });
        text(body, "LED buttons send your observations. A solid-blue report does not confirm this app is connected.", 13, MUTED);
        text(body, "Replies are saved here and reach the laptop when it checks. This does not restart an ended chat session.", 13, MUTED);
        Button toggle = button("Show test details"); body.addView(toggle);
        details = text(body, "No test run in this screen.", 12, MUTED);
        details.setTypeface(Typeface.MONOSPACE); details.setTextIsSelectable(true); details.setVisibility(View.GONE);
        toggle.setOnClickListener(v -> {
            boolean show = details.getVisibility() != View.VISIBLE;
            details.setVisibility(show ? View.VISIBLE : View.GONE);
            toggle.setText(show ? "Hide test details" : "Show test details");
        });
        try {
            channel = new CompanionChannel(this);
            if (channel.hasUnreadHistory()) text(body, "An earlier reply was interrupted or could not be read. Resend it if needed; new replies can still be saved.", 14, MUTED);
        }
        catch (Exception error) { showChannelError(error); start.setEnabled(false); }
    }
    private int dp(int value) { return Math.round(value * getResources().getDisplayMetrics().density); }
    private TextView text(LinearLayout parent, String value, int size, int color) {
        TextView view = new TextView(this);
        view.setText(value); view.setTextSize(size); view.setTextColor(color); view.setPadding(0, dp(4), 0, dp(4));
        parent.addView(view, new LinearLayout.LayoutParams(-1, -2)); return view;
    }
    private Button button(String label) {
        Button button = new Button(this);
        button.setText(label); button.setAllCaps(false); button.setTextSize(16);
        button.setTextColor(WHITE); button.setMinHeight(dp(60));
        button.setBackgroundTintList(android.content.res.ColorStateList.valueOf(Color.rgb(38, 91, 160)));
        return button;
    }
    private LinearLayout horizontal(LinearLayout parent) {
        LinearLayout row = new LinearLayout(this); row.setOrientation(LinearLayout.HORIZONTAL);
        parent.addView(row, new LinearLayout.LayoutParams(-1, -2)); return row;
    }
    private LinearLayout.LayoutParams equal() {
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(0, -2, 1);
        p.setMargins(dp(2), dp(2), dp(2), dp(2)); return p;
    }
    private void row(LinearLayout parent, String left, String right) {
        LinearLayout row = horizontal(parent);
        for (String value : new String[]{left, right}) {
            Button button = button(value); row.addView(button, equal());
            button.setOnClickListener(v -> report("user_status", value));
        }
    }
    private boolean report(String kind, String value) {
        if (channel == null) { linkState.setText("Message log unavailable; reply not saved"); return false; }
        try {
            channel.emit(kind, value, messageId, "user"); displayedReply = null; refreshMessages(); return true;
        } catch (Exception error) { showChannelError(error); return false; }
    }
    private void refreshMessages() {
        if (channel == null) return;
        try {
            JSONObject inbox = channel.inbox();
            if (inbox != null) {
                String id = inbox.getString("id"); String message = inbox.getString("text");
                if (!id.equals(messageId)) {
                    messageId = id; instruction.setText(message);
                }
                if (!id.equals(getPreferences(0).getString("displayed_message_id", null))) {
                    channel.emit("message_seen", "Instruction displayed on phone", id, "app");
                    getPreferences(0).edit().putString("displayed_message_id", id).apply();
                }
            }
            JSONObject link = channel.link();
            if (link != null) {
                long checked = link.getLong("checked_at_ms");
                if (checked != lastHeartbeat) {
                    initialHeartbeatAge = lastHeartbeat == 0 ? Math.max(0, System.currentTimeMillis() - checked) : 0;
                    lastHeartbeat = checked; heartbeatObservedAt = SystemClock.elapsedRealtime();
                }
                long seconds = (initialHeartbeatAge + SystemClock.elapsedRealtime() - heartbeatObservedAt) / 1000;
                String linkLabel = seconds < 10 ? "Laptop checked just now" : "Laptop last checked about " + (seconds / 10 * 10) + "s ago · replies stay saved";
                if (!linkLabel.contentEquals(linkState.getText())) linkState.setText(linkLabel);
                receivedUserIds = link.optJSONArray("acknowledged_user_event_ids");
            }
            String signature = channel.latestUserText() + "\n" + receivedUserIds;
            if (!signature.equals(displayedReply)) {
                String delivery = channel.latestUserDelivered(receivedUserIds) ? "Reached laptop" : "Saved · waiting for laptop";
                replyState.setText(channel.hasUserReply() ? "You: " + channel.latestUserText() + "\n" + delivery : "No reply sent yet");
                displayedReply = signature;
            }
            lastChannelError = null;
        } catch (Exception error) { showChannelError(error); }
    }
    private void showChannelError(Exception error) {
        String message = error.getClass().getSimpleName() + ": " + error.getMessage();
        if (!message.equals(lastChannelError)) { lastChannelError = message; linkState.setText("Message link error: " + message); }
    }
    private void startProbe() {
        if (active != null || channel == null) return;
        if (Build.VERSION.SDK_INT >= 31 && checkSelfPermission(Manifest.permission.BLUETOOTH_CONNECT) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.BLUETOOTH_CONNECT}, 1); return;
        }
        start.setEnabled(false); stop.setEnabled(true);
        active = new ProbeSession(messageId); new Thread(active, "mx-identity-probe").start();
    }
    private final class ProbeSession implements Runnable {
        final String parentMessageId;
        final StringBuilder transcript = new StringBuilder();
        volatile boolean cancelled;
        volatile BluetoothSocket socket;
        ProbeSession(String messageId) { parentMessageId = messageId; }
        void closeSocket() { BluetoothSocket owned = socket; if (owned != null) try { owned.close(); } catch (Exception ignored) { } }
        void cancel() { cancelled = true; closeSocket(); }
        void checkCancelled() throws Exception { if (cancelled) throw new InterruptedException("Stopped by user or screen closed"); }
        void log(String value) {
            transcript.append(System.currentTimeMillis()).append(' ').append(value).append('\n');
            try { channel.emit("probe_log", value, parentMessageId, "probe"); }
            catch (Exception error) { main.post(() -> { if (!destroyed) showChannelError(error); }); }
            String snapshot = transcript.toString(); main.post(() -> { if (!destroyed && active == this) details.setText(snapshot); });
        }
        void status(String value) {
            try { channel.emit("probe_status", value, parentMessageId, "probe"); }
            catch (Exception error) { main.post(() -> { if (!destroyed) showChannelError(error); }); }
            main.post(() -> { if (!destroyed && active == this) probeState.setText(value); });
        }
        @Override public void run() {
            ScheduledExecutorService timer = Executors.newSingleThreadScheduledExecutor();
            ScheduledFuture<?> deadline = null;
            String result = "Test ended";
            try {
                checkCancelled();
                BluetoothAdapter adapter = getSystemService(BluetoothManager.class).getAdapter();
                if (adapter == null || !adapter.isEnabled()) throw new IllegalStateException("Bluetooth unavailable");
                ArrayList<BluetoothDevice> matches = new ArrayList<>();
                for (BluetoothDevice device : adapter.getBondedDevices()) if ("OBDLink MX".equals(device.getName())) matches.add(device);
                if (matches.size() != 1) throw new IllegalStateException("Expected one paired OBDLink MX; found " + matches.size());
                BluetoothDevice device = matches.get(0); log("DEVICE " + device.getName() + " " + device.getAddress());
                socket = device.createRfcommSocketToServiceRecord(SPP); checkCancelled();
                deadline = timer.schedule(this::closeSocket, 15, TimeUnit.SECONDS);
                log("CONNECT secure RFCOMM SPP"); status("Adapter: connecting to MX…");
                socket.connect(); deadline.cancel(false); checkCancelled();
                log("CONNECTED"); status("Adapter: connected · reading identity");
                InputStream in = socket.getInputStream();
                ByteArrayOutputStream prelude = new ByteArrayOutputStream();
                long quietUntil = SystemClock.elapsedRealtime() + 800;
                while (SystemClock.elapsedRealtime() < quietUntil) {
                    checkCancelled();
                    while (in.available() > 0) {
                        checkCancelled();
                        if (prelude.size() >= 8192) throw new IllegalStateException("Startup output exceeded capture bound");
                        int value = in.read(); if (value < 0) throw new IllegalStateException("Stream ended"); prelude.write(value);
                    }
                    Thread.sleep(20);
                }
                if (prelude.size() > 0) log("PRELUDE_HEX " + hex(prelude.toByteArray()));
                for (String query : QUERIES) {
                    checkCancelled(); deadline = timer.schedule(this::closeSocket, 6, TimeUnit.SECONDS);
                    log("TX " + query + " [CR]"); socket.getOutputStream().write((query + "\r").getBytes(StandardCharsets.US_ASCII)); socket.getOutputStream().flush();
                    ByteArrayOutputStream reply = new ByteArrayOutputStream(); boolean prompt = false;
                    long until = SystemClock.elapsedRealtime() + 5000;
                    while (SystemClock.elapsedRealtime() < until && !prompt) {
                        checkCancelled();
                        while (in.available() > 0 && !prompt) {
                            checkCancelled();
                            if (reply.size() >= 8192) throw new IllegalStateException("Reply exceeded capture bound");
                            int value = in.read(); if (value < 0) throw new IllegalStateException("Stream ended"); reply.write(value); prompt = value == '>';
                        }
                        if (!prompt) Thread.sleep(20);
                    }
                    log("RX_HEX " + hex(reply.toByteArray()));
                    log("RX_TEXT " + new String(reply.toByteArray(), StandardCharsets.US_ASCII).replace("\r", "\\r").replace("\n", "\\n"));
                    if (!prompt) throw new IllegalStateException("No prompt; stopped before next query"); deadline.cancel(false);
                }
                log("COMPLETE: five adapter-local queries; no ECU requests"); result = "Identity read complete · disconnected";
            } catch (Exception error) {
                result = cancelled ? "Test stopped · disconnected" : "Test failed · disconnected · " + error.getMessage();
                log("STOP " + error.getClass().getSimpleName() + ": " + error.getMessage());
            } finally {
                if (deadline != null) deadline.cancel(false); closeSocket(); timer.shutdownNow(); log("DISCONNECTED");
                try {
                    File file = new File(getFilesDir(), "identity-" + System.currentTimeMillis() + ".txt");
                    try (FileOutputStream out = new FileOutputStream(file)) { out.write(transcript.toString().getBytes(StandardCharsets.UTF_8)); }
                    log("SAVED " + file.getName());
                } catch (Exception error) { log("SAVE FAILED " + error.getMessage()); }
                status(result);
                main.post(() -> { if (active == this) { active = null; if (!destroyed) { start.setEnabled(true); stop.setEnabled(false); } } });
            }
        }
    }
    private static String hex(byte[] bytes) {
        StringBuilder value = new StringBuilder(); for (byte b : bytes) value.append(String.format("%02X", b & 255)); return value.toString();
    }
    @Override protected void onStart() { super.onStart(); foreground = true; main.removeCallbacks(poll); main.post(poll); }
    @Override protected void onStop() { foreground = false; main.removeCallbacks(poll); if (active != null) active.cancel(); super.onStop(); }
    @Override protected void onDestroy() { destroyed = true; if (active != null) active.cancel(); super.onDestroy(); }
}
