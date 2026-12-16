package dev.tyler.research.mxidentity;

import android.app.Activity;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothManager;
import android.bluetooth.BluetoothSocket;
import android.os.Bundle;
import android.os.Build;
import android.Manifest;
import android.content.pm.PackageManager;
import android.os.SystemClock;
import android.widget.Button;
import android.view.WindowInsets;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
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

/** Temporary research probe. Fixed identity queries only; no configurable sender. */
public final class MainActivity extends Activity {
    private static final String[] QUERIES = {"ATI", "STDI", "STI", "STIX", "STMFR"};
    private static final UUID SPP = UUID.fromString("00001101-0000-1000-8000-00805f9b34fb");
    private final StringBuilder transcript = new StringBuilder();
    private volatile BluetoothSocket socket;
    private TextView output;
    private Button start;
    private volatile boolean cancelled;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        LinearLayout layout = new LinearLayout(this);
        layout.setOrientation(LinearLayout.VERTICAL);
        layout.setPadding(32, 64, 32, 32);
        start = new Button(this);
        start.setText("Read adapter identity");
        output = new TextView(this);
        output.setText("Paired OBDLink MX only. Reads identity and firmware, then disconnects.\n");
        ScrollView scroll = new ScrollView(this);
        scroll.addView(output);
        layout.addView(start);
        layout.addView(scroll);
        setContentView(layout);
        layout.setOnApplyWindowInsetsListener((view, insets) -> {
            int top = Build.VERSION.SDK_INT >= 30 ? insets.getInsets(WindowInsets.Type.systemBars()).top : insets.getSystemWindowInsetTop();
            int bottom = Build.VERSION.SDK_INT >= 30 ? insets.getInsets(WindowInsets.Type.systemBars()).bottom : insets.getSystemWindowInsetBottom();
            view.setPadding(32, top + 32, 32, bottom + 32);
            return insets;
        });
        layout.requestApplyInsets();
        start.setOnClickListener(v -> {
            if (Build.VERSION.SDK_INT >= 31 && checkSelfPermission(Manifest.permission.BLUETOOTH_CONNECT) != PackageManager.PERMISSION_GRANTED) {
                requestPermissions(new String[]{Manifest.permission.BLUETOOTH_CONNECT}, 1);
                return;
            }
            start.setEnabled(false);
            new Thread(this::probe, "mx-identity-probe").start();
        });
    }

    private synchronized void log(String text) {
        transcript.append(System.currentTimeMillis()).append(" ").append(text).append('\n');
        final String display = transcript.toString();
        runOnUiThread(() -> output.setText(display));
    }

    private void closeSocket() {
        BluetoothSocket current = socket;
        if (current != null) try { current.close(); } catch (Exception ignored) { }
    }

    private void probe() {
        ScheduledExecutorService timer = Executors.newSingleThreadScheduledExecutor();
        ScheduledFuture<?> deadline = null;
        try {
            BluetoothAdapter adapter = getSystemService(BluetoothManager.class).getAdapter();
            if (adapter == null || !adapter.isEnabled()) throw new IllegalStateException("Bluetooth unavailable");
            ArrayList<BluetoothDevice> matches = new ArrayList<>();
            for (BluetoothDevice device : adapter.getBondedDevices()) {
                if ("OBDLink MX".equals(device.getName())) matches.add(device);
            }
            if (matches.size() != 1) throw new IllegalStateException("Expected exactly one paired OBDLink MX; found " + matches.size());
            BluetoothDevice device = matches.get(0);
            log("DEVICE " + device.getName() + " " + device.getAddress());
            socket = device.createRfcommSocketToServiceRecord(SPP);
            if (cancelled) throw new IllegalStateException("Cancelled before connect");
            deadline = timer.schedule(this::closeSocket, 15, TimeUnit.SECONDS);
            log("CONNECT secure RFCOMM SPP");
            socket.connect();
            deadline.cancel(false);
            log("CONNECTED");
            InputStream in = socket.getInputStream();
            // Retain any startup banner separately; no command is sent to provoke it.
            ByteArrayOutputStream prelude = new ByteArrayOutputStream();
            long quietUntil = SystemClock.elapsedRealtime() + 800;
            while (!cancelled && SystemClock.elapsedRealtime() < quietUntil) {
                while (in.available() > 0) {
                    if (prelude.size() >= 8192) throw new IllegalStateException("Startup output exceeded capture bound");
                    int value = in.read();
                    if (value < 0) throw new IllegalStateException("Stream ended");
                    prelude.write(value);
                }
                Thread.sleep(20);
            }
            if (prelude.size() > 0) log("PRELUDE_HEX " + hex(prelude.toByteArray()));
            for (String query : QUERIES) {
                if (cancelled) throw new IllegalStateException("Cancelled");
                deadline = timer.schedule(this::closeSocket, 6, TimeUnit.SECONDS);
                log("TX " + query + " [CR]");
                socket.getOutputStream().write((query + "\r").getBytes(StandardCharsets.US_ASCII));
                socket.getOutputStream().flush();
                ByteArrayOutputStream reply = new ByteArrayOutputStream();
                boolean prompt = false;
                long until = SystemClock.elapsedRealtime() + 5000;
                while (!cancelled && SystemClock.elapsedRealtime() < until && !prompt) {
                    while (in.available() > 0 && !prompt) {
                        if (reply.size() >= 8192) throw new IllegalStateException("Reply exceeded capture bound");
                        int value = in.read();
                        if (value < 0) throw new IllegalStateException("Stream ended");
                        reply.write(value);
                        prompt = value == '>';
                    }
                    if (!prompt) Thread.sleep(20);
                }
                log("RX_HEX " + hex(reply.toByteArray()));
                log("RX_TEXT " + new String(reply.toByteArray(), StandardCharsets.US_ASCII).replace("\r", "\\r").replace("\n", "\\n"));
                if (!prompt) throw new IllegalStateException("No prompt; stopping to avoid overlapping queries");
                deadline.cancel(false);
            }
            log("COMPLETE: five adapter-local queries; no ECU requests");
        } catch (Exception e) {
            log("STOP " + e.getClass().getSimpleName() + ": " + e.getMessage());
        } finally {
            if (deadline != null) deadline.cancel(false);
            closeSocket();
            timer.shutdownNow();
            log("DISCONNECTED");
            try {
                File file = new File(getFilesDir(), "identity-" + System.currentTimeMillis() + ".txt");
                synchronized (this) {
                    try (FileOutputStream out = new FileOutputStream(file)) {
                        out.write(transcript.toString().getBytes(StandardCharsets.UTF_8));
                    }
                }
                log("SAVED " + file.getName());
            } catch (Exception e) { log("SAVE FAILED " + e.getMessage()); }
        }
    }

    private static String hex(byte[] bytes) {
        StringBuilder value = new StringBuilder();
        for (byte b : bytes) value.append(String.format("%02X", b & 255));
        return value.toString();
    }

    @Override protected void onDestroy() {
        cancelled = true;
        closeSocket();
        super.onDestroy();
    }
}
