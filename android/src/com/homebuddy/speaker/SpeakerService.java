package com.homebuddy.speaker;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.Service;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.hardware.Sensor;
import android.hardware.SensorEvent;
import android.hardware.SensorEventListener;
import android.hardware.SensorManager;
import android.media.AudioAttributes;
import android.media.AudioFormat;
import android.media.AudioTrack;
import android.net.wifi.WifiManager;
import android.os.Build;
import android.os.IBinder;
import android.os.PowerManager;
import android.os.SystemClock;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.ServerSocket;
import java.net.Socket;

/**
 * Plays Sara's voice on this phone. The Mac connects to PORT and sends one line "PCM <rate>\n",
 * then raw 16-bit mono samples as they arrive from the voice model, then closes its side.
 * The phone plays them as they come and answers "done\n" once the last sample was heard,
 * so the Mac knows when she stopped talking. One voice at a time: lines wait their turn.
 * Two more one-line commands: "SHOW <text>" puts text on the screen (\n as a literal backslash-n),
 * "LIGHT" answers the room's light in lux (-1 without a light sensor), and "CAPS" lists what this
 * version supports ("speaker screen light"), so the Mac uses only that.
 */
public class SpeakerService extends Service {
    static final int PORT = 8081;
    private static final String CHANNEL = "speaker";
    private PowerManager.WakeLock wake;
    private WifiManager.WifiLock wifi;
    private Thread server;
    static volatile String shown = "";  // what MainActivity puts on the screen
    static volatile float lux = -1;
    static volatile boolean hasLight = false;

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        NotificationManager nm = getSystemService(NotificationManager.class);
        nm.createNotificationChannel(new NotificationChannel(CHANNEL, "Sara speaker", NotificationManager.IMPORTANCE_LOW));
        Notification n = new Notification.Builder(this, CHANNEL)
                .setContentTitle("Sara speaker")
                .setContentText("Listening for Sara's voice on port " + PORT)
                .setSmallIcon(android.R.drawable.ic_lock_silent_mode_off)
                .setOngoing(true)
                .build();
        if (Build.VERSION.SDK_INT >= 29) {
            startForeground(1, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PLAYBACK);
        } else {
            startForeground(1, n);
        }
        if (server == null) {
            // screen off must not stop the wifi or the CPU, or she goes silent at night
            wake = getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "sara:speaker");
            wake.acquire();
            wifi = ((WifiManager) getApplicationContext().getSystemService(WIFI_SERVICE))
                    .createWifiLock(WifiManager.WIFI_MODE_FULL_HIGH_PERF, "sara:speaker");
            wifi.acquire();
            SensorManager sm = getSystemService(SensorManager.class);
            Sensor light = sm.getDefaultSensor(Sensor.TYPE_LIGHT);
            hasLight = light != null;
            if (light != null) {
                sm.registerListener(new SensorEventListener() {
                    public void onSensorChanged(SensorEvent e) { lux = e.values[0]; }
                    public void onAccuracyChanged(Sensor s, int a) { }
                }, light, SensorManager.SENSOR_DELAY_NORMAL);
            }
            server = new Thread(new Runnable() { public void run() { serve(); } }, "speaker");
            server.start();
        }
        return START_STICKY;
    }

    private void serve() {
        while (true) {
            try (ServerSocket socket = new ServerSocket(PORT)) {
                while (true) {
                    try (Socket client = socket.accept()) {
                        client.setSoTimeout(30000);
                        play(client.getInputStream(), client.getOutputStream());
                    } catch (Exception e) {
                        // one broken line must not stop the speaker
                    }
                }
            } catch (Exception e) {
                SystemClock.sleep(2000); // port busy or network change: try again
            }
        }
    }

    private static String readLine(InputStream in) throws Exception {
        ByteArrayOutputStream line = new ByteArrayOutputStream();
        for (int b; (b = in.read()) != -1 && b != '\n'; ) {
            if (line.size() > 4000) throw new Exception("header too long");
            line.write(b);
        }
        return line.toString("UTF-8").trim();
    }

    private static void play(InputStream in, OutputStream out) throws Exception {
        String first = readLine(in);
        if (first.startsWith("SHOW ")) {
            shown = first.substring(5).replace("\\n", "\n");
            out.write("ok\n".getBytes("UTF-8"));
            return;
        }
        if (first.equals("CAPS")) {  // what this version can do; older versions close the socket instead
            out.write(("speaker screen" + (hasLight ? " light" : "") + "\n").getBytes("UTF-8"));
            return;
        }
        if (first.equals("LIGHT")) {
            out.write((lux + "\n").getBytes("UTF-8"));
            return;
        }
        String[] header = first.split(" ");
        if (header.length != 2 || !header[0].equals("PCM")) throw new Exception("bad header");
        int rate = Integer.parseInt(header[1]);
        if (rate < 8000 || rate > 48000) throw new Exception("bad rate");
        int min = AudioTrack.getMinBufferSize(rate, AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_16BIT);
        AudioTrack track = new AudioTrack.Builder()
                .setAudioAttributes(new AudioAttributes.Builder()
                        .setUsage(AudioAttributes.USAGE_ASSISTANT)
                        .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
                .setAudioFormat(new AudioFormat.Builder().setSampleRate(rate)
                        .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                        .setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build())
                .setBufferSizeInBytes(min * 4)
                .setTransferMode(AudioTrack.MODE_STREAM)
                .build();
        long frames = 0;
        try {
            track.play();
            byte[] buf = new byte[4096];
            int carry = -1; // an odd byte left over: samples are 2 bytes and must not be split
            for (int n; (n = in.read(buf, carry >= 0 ? 1 : 0, buf.length - 1)) != -1; ) {
                if (carry >= 0) { buf[0] = (byte) carry; n += 1; carry = -1; }
                if (n % 2 == 1) { carry = buf[n - 1] & 0xff; n -= 1; }
                track.write(buf, 0, n);
                frames += n / 2;
            }
            // wait until the speaker has really played the last sample
            long end = SystemClock.uptimeMillis() + 2000 + frames * 1000 / rate;
            while (track.getPlaybackHeadPosition() < frames && SystemClock.uptimeMillis() < end) {
                SystemClock.sleep(20);
            }
        } finally {
            track.stop();
            track.release();
        }
        out.write("done\n".getBytes("UTF-8"));
        out.flush();
    }

    @Override
    public void onDestroy() {
        if (wake != null && wake.isHeld()) wake.release();
        if (wifi != null && wifi.isHeld()) wifi.release();
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
