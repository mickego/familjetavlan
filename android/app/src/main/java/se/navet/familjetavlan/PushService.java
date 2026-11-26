package se.navet.familjetavlan;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.ServiceInfo;
import android.graphics.drawable.Icon;
import android.os.Build;
import android.os.IBinder;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;

/**
 * Tar emot notiser direkt från Familjetavlans server (utan Home Assistant-appen).
 * Håller en SSE-ström öppen mot /api/push/stream och visar notiserna som vanliga Android-notiser,
 * med knapparna Klar / Fixar det / Uppfattat.
 */
public class PushService extends Service {

    static final String CH_ALERT = "ft_alerts";
    static final String CH_STATUS = "ft_status";
    private volatile boolean running = false;
    private volatile Thread worker;

    static void start(Context c) {
        Intent i = new Intent(c, PushService.class);
        try {
            if (Build.VERSION.SDK_INT >= 26) {
                c.startForegroundService(i);
            } else {
                c.startService(i);
            }
        } catch (Exception ignored) {
        }
    }

    static void stop(Context c) {
        c.stopService(new Intent(c, PushService.class));
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        createChannels(this);
        Notification.Builder b = Build.VERSION.SDK_INT >= 26 ? new Notification.Builder(this, CH_STATUS) : new Notification.Builder(this);
        b.setContentTitle("Familjetavlan")
                .setContentText("Tar emot notiser")
                .setSmallIcon(android.R.drawable.stat_notify_chat)
                .setOngoing(true)
                .setContentIntent(openApp(this));
        if (Build.VERSION.SDK_INT >= 34) {
            startForeground(1, b.build(), ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE);
        } else {
            startForeground(1, b.build());
        }
        if (!running) {
            running = true;
            worker = new Thread(new Runnable() {
                @Override
                public void run() {
                    loop();
                }
            }, "ft-push");
            worker.start();
        }
        return START_STICKY;
    }

    @Override
    public void onDestroy() {
        running = false;
        Thread t = worker;
        if (t != null) {
            t.interrupt();
        }
        super.onDestroy();
    }

    static void createChannels(Context c) {
        if (Build.VERSION.SDK_INT < 26) {
            return;
        }
        NotificationManager nm = (NotificationManager) c.getSystemService(Context.NOTIFICATION_SERVICE);
        NotificationChannel st = new NotificationChannel(CH_STATUS, "Anslutning", NotificationManager.IMPORTANCE_MIN);
        st.setShowBadge(false);
        nm.createNotificationChannel(st);
        NotificationChannel al = new NotificationChannel(CH_ALERT, "Notiser från Familjetavlan", NotificationManager.IMPORTANCE_HIGH);
        nm.createNotificationChannel(al);
    }

    static PendingIntent openApp(Context c) {
        Intent i = new Intent(c, MainActivity.class);
        i.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        return PendingIntent.getActivity(c, 0, i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    static String normalize(String u) {
        u = u == null ? "" : u.trim();
        if (u.isEmpty()) {
            return "";
        }
        if (!u.startsWith("http://") && !u.startsWith("https://")) {
            u = "http://" + u;
        }
        while (u.endsWith("/")) {
            u = u.substring(0, u.length() - 1);
        }
        return u;
    }

    static HttpURLConnection open(String base, String path, String pin, int readMs) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL(base + path).openConnection();
        c.setConnectTimeout(6000);
        c.setReadTimeout(readMs);
        if (!pin.isEmpty()) {
            c.setRequestProperty("X-Pin", pin);
        }
        return c;
    }

    /** POST mot första adress som svarar. Returnerar true vid lyckat svar. */
    static boolean post(SharedPreferences sp, String path, String json) {
        String[] bases = {normalize(sp.getString("url", "")), normalize(sp.getString("url2", ""))};
        String pin = sp.getString("pin", "").trim();
        for (String base : bases) {
            if (base.isEmpty()) {
                continue;
            }
            try {
                HttpURLConnection c = open(base, path, pin, 8000);
                c.setRequestMethod("POST");
                c.setDoOutput(true);
                c.setRequestProperty("Content-Type", "application/json");
                OutputStream os = c.getOutputStream();
                os.write(json.getBytes("UTF-8"));
                os.close();
                int code = c.getResponseCode();
                c.disconnect();
                if (code >= 200 && code < 300) {
                    return true;
                }
            } catch (Exception ignored) {
            }
        }
        return false;
    }

    private void loop() {
        SharedPreferences sp = getSharedPreferences(MainActivity.PREFS, MODE_PRIVATE);
        int backoff = 3;
        while (running) {
            String person = sp.getString("pushPerson", "");
            if (person.isEmpty()) {
                break;
            }
            String pin = sp.getString("pin", "").trim();
            String[] bases = {normalize(sp.getString("url", "")), normalize(sp.getString("url2", ""))};
            boolean gotAny = false;
            for (String base : bases) {
                if (base.isEmpty() || !running) {
                    continue;
                }
                try {
                    long since = sp.getLong("pushLast", 0);
                    HttpURLConnection c = open(base, "/api/push/stream?person=" + person + "&since=" + since, pin, 70000);
                    if (c.getResponseCode() != 200) {
                        c.disconnect();
                        continue;
                    }
                    gotAny = true;
                    backoff = 3;
                    BufferedReader r = new BufferedReader(new InputStreamReader(c.getInputStream(), "UTF-8"));
                    String line;
                    while (running && (line = r.readLine()) != null) {
                        if (line.startsWith("data:")) {
                            handle(sp, person, line.substring(5).trim());
                        }
                    }
                    c.disconnect();
                } catch (Exception ignored) {
                }
            }
            if (!running) {
                break;
            }
            try {
                Thread.sleep((gotAny ? 2 : backoff) * 1000L);
            } catch (InterruptedException e) {
                break;
            }
            backoff = Math.min(60, backoff * 2);
        }
        running = false;
    }

    private void handle(SharedPreferences sp, String person, String data) {
        try {
            FtWidget.refreshAll(getApplicationContext());
            JSONObject o = new JSONObject(data);
            long id = o.optLong("id", 0);
            if (id > 0) {
                sp.edit().putLong("pushLast", id).apply();
            }
            String tag = o.optString("tag", "ft" + id);
            Notification.Builder b = Build.VERSION.SDK_INT >= 26 ? new Notification.Builder(this, CH_ALERT) : new Notification.Builder(this);
            b.setContentTitle(o.optString("title", "Familjetavlan"))
                    .setContentText(o.optString("message", ""))
                    .setStyle(new Notification.BigTextStyle().bigText(o.optString("message", "")))
                    .setSmallIcon(android.R.drawable.stat_notify_chat)
                    .setAutoCancel(true)
                    .setContentIntent(openApp(this));
            if (Build.VERSION.SDK_INT < 26) {
                b.setPriority(Notification.PRIORITY_HIGH);
                b.setDefaults(Notification.DEFAULT_ALL);
            }
            JSONArray acts = o.optJSONArray("actions");
            int nid = tag.hashCode();
            for (int i = 0; acts != null && i < acts.length() && i < 3; i++) {
                JSONObject a = acts.getJSONObject(i);
                Intent in = new Intent(this, PushActionReceiver.class);
                in.setAction("se.navet.familjetavlan.PUSH_ACTION");
                in.putExtra("person", person);
                in.putExtra("action", a.optString("a"));
                in.putExtra("nid", nid);
                PendingIntent pi = PendingIntent.getBroadcast(this, nid * 7 + i, in, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
                b.addAction(new Notification.Action.Builder(Icon.createWithResource(this, android.R.drawable.ic_menu_send), a.optString("t"), pi).build());
            }
            NotificationManager nm = (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
            nm.notify(nid, b.build());
        } catch (Exception ignored) {
        }
    }
}
