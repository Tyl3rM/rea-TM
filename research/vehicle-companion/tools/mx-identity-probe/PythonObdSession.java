package dev.tyler.research.mxidentity;

import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothManager;
import android.bluetooth.BluetoothSocket;
import android.content.Context;
import android.net.LocalServerSocket;
import android.net.LocalSocket;
import android.os.SystemClock;
import org.json.JSONObject;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.ScheduledFuture;
import java.util.concurrent.TimeUnit;

/** One bounded, read-only ELM session, reached through an explicit ADB forward. */
final class PythonObdSession implements Runnable {
    interface Listener {
        void status(PythonObdSession session, String value);
        void log(PythonObdSession session, String value);
        void finished(PythonObdSession session, boolean released);
    }

    private static final Set<String> ALLOWED = new HashSet<>(Arrays.asList(
        "ATI", "ATD", "ATE0", "ATL0", "ATS1", "ATH1", "ATCAF1", "ATCFC1",
        "ATAT1", "ATSTFF", "ATSP0", "0100", "ATDPN", "010D", "010C",
        "0900", "0902", "ATSH7E0", "ATCRA7E8", "2181"));
    private static final UUID SPP = UUID.fromString("00001101-0000-1000-8000-00805f9b34fb");
    private static final int MAX_COMMAND_BYTES = ALLOWED.stream().mapToInt(String::length).max().orElse(0);
    private static final int CAPTURE_BYTES = 8192;
    private static PythonObdSession owner;

    static synchronized PythonObdSession acquire(Context context, CompanionChannel channel, String messageId) {
        if (owner != null) throw new IllegalStateException("An earlier Python session still owns its resources");
        owner = new PythonObdSession(context.getApplicationContext(), channel, messageId);
        return owner;
    }
    static synchronized PythonObdSession current() { return owner; }

    final String sessionId = UUID.randomUUID().toString();
    private final String socketName = "dev.tyler.research.mxidentity.obd." + sessionId;
    private final Context context;
    private final CompanionChannel channel;
    private final String messageId;
    private final StringBuilder transcript = new StringBuilder();
    private final Object resources = new Object();
    private volatile Listener listener;
    private volatile boolean cancelled;
    private volatile boolean workerFinished;
    private volatile String stopReason;
    private BluetoothSocket bluetooth;
    private LocalServerSocket server;
    private LocalSocket host;
    private int transmittedCommands;

    private PythonObdSession(Context context, CompanionChannel channel, String messageId) {
        this.context = context; this.channel = channel; this.messageId = messageId;
    }
    void listen(Listener value) { listener = value; }

    void cancel() {
        stopReason = "Stopped by user or screen closed";
        cancelled = true;
        boolean released = closeResources();
        if (workerFinished) finishOwnership(released);
    }
    private void timeout(String reason) {
        stopReason = reason; cancelled = true; closeResources();
    }
    private void checkActive() throws Exception {
        if (cancelled) throw new InterruptedException(stopReason == null ? "Session cancelled" : stopReason);
    }

    @Override public void run() {
        ScheduledExecutorService timer = Executors.newSingleThreadScheduledExecutor();
        ScheduledFuture<?> phaseDeadline = null;
        ScheduledFuture<?> sessionDeadline = timer.schedule(() -> timeout("120-second research session deadline"), 120, TimeUnit.SECONDS);
        String result = "Python read-only session finished";
        String failure = null;
        try {
            publish("connecting", null);
            status("Python OBD: connecting to MX…");
            checkActive();
            BluetoothAdapter adapter = context.getSystemService(BluetoothManager.class).getAdapter();
            if (adapter == null || !adapter.isEnabled()) throw new IllegalStateException("Bluetooth unavailable");
            ArrayList<BluetoothDevice> matches = new ArrayList<>();
            for (BluetoothDevice device : adapter.getBondedDevices()) if ("OBDLink MX".equals(device.getName())) matches.add(device);
            if (matches.size() != 1) throw new IllegalStateException("Expected one paired OBDLink MX; found " + matches.size());
            BluetoothDevice device = matches.get(0);
            log("DEVICE " + device.getName() + " " + device.getAddress());
            BluetoothSocket connected = device.createRfcommSocketToServiceRecord(SPP);
            synchronized (resources) { bluetooth = connected; }
            checkActive();
            phaseDeadline = timer.schedule(() -> timeout("15-second Bluetooth connection deadline"), 15, TimeUnit.SECONDS);
            connected.connect(); phaseDeadline.cancel(false); checkActive();
            log("CONNECTED secure RFCOMM SPP");
            InputStream fromAdapter = connected.getInputStream();
            OutputStream toAdapter = connected.getOutputStream();
            capturePrelude(fromAdapter);

            LocalServerSocket listening = new LocalServerSocket(socketName);
            synchronized (resources) { server = listening; }
            checkActive();
            publish("listening", null);
            status("Python OBD: connected · waiting for laptop");
            phaseDeadline = timer.schedule(() -> timeout("30-second laptop connection deadline"), 30, TimeUnit.SECONDS);
            LocalSocket accepted = listening.accept();
            synchronized (resources) { host = accepted; }
            phaseDeadline.cancel(false); checkActive();
            accepted.setSoTimeout(15000);
            publish("connected", null);
            status("Python OBD: laptop connected · read-only commands");
            InputStream fromHost = accepted.getInputStream();
            OutputStream toHost = accepted.getOutputStream();
            while (true) {
                checkActive();
                String command = readCommand(fromHost);
                if (command == null) break;
                if (!ALLOWED.contains(command)) throw new IllegalArgumentException("Command outside read-only profile: " + command);
                checkActive();
                log("TX " + command + " [CR]");
                toAdapter.write((command + "\r").getBytes(StandardCharsets.US_ASCII));
                toAdapter.flush(); transmittedCommands++;
                relayReply(fromAdapter, toHost, "0100".equals(command) ? 30000 : 10000);
            }
            log("HOST disconnected normally; transmitted " + transmittedCommands + " allowlisted commands");
        } catch (Exception error) {
            failure = stopReason == null ? error.getClass().getSimpleName() + ": " + error.getMessage() : stopReason;
            result = "Python OBD stopped: " + failure;
            log("STOP " + failure);
        } finally {
            if (phaseDeadline != null) phaseDeadline.cancel(false);
            sessionDeadline.cancel(false); timer.shutdownNow();
            boolean released = closeResources();
            if (!released) { result = "Python OBD cleanup incomplete · press Stop to retry"; failure = "Owned socket cleanup incomplete"; }
            try { publish(released && failure == null ? "closed" : "failed", failure); }
            catch (Exception error) { log("STATE SAVE FAILED " + error.getMessage()); }
            status(result);
            saveTranscript();
            workerFinished = true;
            finishOwnership(released);
        }
    }

    private void capturePrelude(InputStream in) throws Exception {
        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        long until = SystemClock.elapsedRealtime() + 800;
        while (SystemClock.elapsedRealtime() < until) {
            checkActive();
            while (in.available() > 0) {
                if (bytes.size() >= CAPTURE_BYTES) throw new IllegalStateException("Startup capture exceeded 8192 bytes");
                int value = in.read(); if (value < 0) throw new IllegalStateException("Adapter stream ended"); bytes.write(value);
            }
            Thread.sleep(20);
        }
        if (bytes.size() != 0) log("PRELUDE_HEX " + hex(bytes.toByteArray()));
    }

    private String readCommand(InputStream in) throws Exception {
        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        while (true) {
            checkActive();
            int value = in.read();
            if (value < 0) {
                if (bytes.size() != 0) throw new IllegalArgumentException("Host disconnected during a command");
                return null;
            }
            if (value == '\n' && bytes.size() == 0) continue;
            if (value == '\r') {
                if (bytes.size() == 0) throw new IllegalArgumentException("Empty commands are not allowed");
                return new String(bytes.toByteArray(), StandardCharsets.US_ASCII);
            }
            if (value < 0x20 || value > 0x7e || bytes.size() >= MAX_COMMAND_BYTES)
                throw new IllegalArgumentException("Malformed command outside the read-only profile");
            bytes.write(value);
        }
    }

    private void relayReply(InputStream fromAdapter, OutputStream toHost, long timeoutMs) throws Exception {
        ByteArrayOutputStream reply = new ByteArrayOutputStream();
        boolean prompt = false;
        long until = SystemClock.elapsedRealtime() + timeoutMs;
        try {
            while (!prompt && SystemClock.elapsedRealtime() < until) {
                checkActive();
                while (fromAdapter.available() > 0 && !prompt) {
                    if (reply.size() >= CAPTURE_BYTES) throw new IllegalStateException("Response capture exceeded 8192 bytes");
                    int value = fromAdapter.read();
                    if (value < 0) throw new IllegalStateException("Adapter stream ended");
                    reply.write(value); prompt = value == '>';
                }
                if (!prompt) Thread.sleep(10);
            }
        } finally {
            byte[] raw = reply.toByteArray();
            log("RX_HEX " + hex(raw));
            // Return original bytes even on a partial response; never fabricate a prompt.
            if (raw.length != 0) { toHost.write(raw); toHost.flush(); }
        }
        if (!prompt) throw new IllegalStateException("No prompt within " + timeoutMs + " ms; session stopped");
    }

    private boolean closeResources() {
        synchronized (resources) {
            if (host != null) try { host.close(); host = null; } catch (Exception error) { log("HOST CLOSE FAILED " + error.getMessage()); }
            if (server != null) try { server.close(); server = null; } catch (Exception error) { log("SERVER CLOSE FAILED " + error.getMessage()); }
            if (bluetooth != null) try { bluetooth.close(); bluetooth = null; } catch (Exception error) { log("BLUETOOTH CLOSE FAILED " + error.getMessage()); }
            return host == null && server == null && bluetooth == null;
        }
    }
    private void finishOwnership(boolean released) {
        if (released) synchronized (PythonObdSession.class) { if (owner == this) owner = null; }
        Listener current = listener; if (current != null) current.finished(this, released);
    }
    private void publish(String state, String error) throws Exception {
        JSONObject value = new JSONObject();
        value.put("session_id", sessionId); value.put("socket_name", socketName); value.put("state", state);
        value.put("at_ms", System.currentTimeMillis()); value.put("transmitted_commands", transmittedCommands);
        value.put("reply_capture_limit_bytes", CAPTURE_BYTES);
        value.put("session_deadline_seconds", 120); value.put("host_idle_seconds", 15);
        if (error != null) value.put("error", error);
        File target = new File(context.getFilesDir(), "python-obd-session.json");
        File temporary = new File(context.getFilesDir(), ".python-obd-session-" + sessionId + ".tmp");
        try {
            try (FileOutputStream out = new FileOutputStream(temporary)) { out.write((value.toString() + "\n").getBytes(StandardCharsets.UTF_8)); }
            Files.move(temporary.toPath(), target.toPath(), StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
        } finally { if (temporary.exists()) temporary.delete(); }
    }
    private synchronized void log(String value) {
        transcript.append(System.currentTimeMillis()).append(' ').append(value).append('\n');
        try { channel.emit("probe_log", value, messageId, "probe"); }
        catch (Exception error) { transcript.append("EVENT SAVE FAILED ").append(error.getMessage()).append('\n'); }
        Listener current = listener; if (current != null) current.log(this, transcript.toString());
    }
    private void status(String value) {
        try { channel.emit("probe_status", value, messageId, "probe"); }
        catch (Exception error) { log("EVENT SAVE FAILED " + error.getMessage()); }
        Listener current = listener; if (current != null) current.status(this, value);
    }
    private synchronized void saveTranscript() {
        File file = new File(context.getFilesDir(), "python-obd-" + sessionId + ".txt");
        try (FileOutputStream out = new FileOutputStream(file)) { out.write(transcript.toString().getBytes(StandardCharsets.UTF_8)); }
        catch (Exception error) { status("Python OBD transcript save failed: " + error.getMessage()); }
    }
    private static String hex(byte[] bytes) {
        StringBuilder value = new StringBuilder(); for (byte b : bytes) value.append(String.format("%02X", b & 255)); return value.toString();
    }
}
