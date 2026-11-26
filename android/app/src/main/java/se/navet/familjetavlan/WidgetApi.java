package se.navet.familjetavlan;

import android.content.Context;
import android.content.SharedPreferences;

import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;

/** Hämtar och skickar data för startskärmswidgets. */
public class WidgetApi {
    static volatile String lastErr = "";

    static SharedPreferences prefs(Context c) {
        return c.getSharedPreferences(MainActivity.PREFS, Context.MODE_PRIVATE);
    }

    /** Hämtar /api/widget från första adress som svarar, annars senast sparade svar. */
    static JSONObject load(Context c) {
        return load(c, "");
    }

    static JSONObject load(Context c, String date) {
        lastErr = "";
        SharedPreferences sp = prefs(c);
        String pin = sp.getString("pin", "").trim();
        String[] bases = {PushService.normalize(sp.getString("url", "")), PushService.normalize(sp.getString("url2", ""))};
        for (String base : bases) {
            if (base.isEmpty()) {
                continue;
            }
            try {
                HttpURLConnection h = PushService.open(base, "/api/widget" + (date.isEmpty() ? "" : "?date=" + date), pin, 8000);
                int rc = h.getResponseCode();
                if (rc != 200) {
                    lastErr = base + " svarade " + rc + (rc == 404 ? " (tillägget i Home Assistant behöver uppdateras till 1.14 eller senare)" : rc == 401 || rc == 403 ? " (fel PIN-kod?)" : "");
                }
                if (rc == 200) {
                    BufferedReader r = new BufferedReader(new InputStreamReader(h.getInputStream(), "UTF-8"));
                    StringBuilder sb = new StringBuilder();
                    String ln;
                    while ((ln = r.readLine()) != null) {
                        sb.append(ln);
                    }
                    r.close();
                    h.disconnect();
                    if (date.isEmpty()) {
                        sp.edit().putString("widgetCache", sb.toString()).apply();
                    }
                    return new JSONObject(sb.toString());
                }
                h.disconnect();
            } catch (Exception e) {
                lastErr = base + ": " + e.getMessage();
            }
        }
        if (bases[0].isEmpty() && bases[1].isEmpty()) {
            lastErr = "Ingen adress är ifylld i appens inställningar";
        }
        try {
            String cached = sp.getString("widgetCache", "");
            return cached.isEmpty() ? null : new JSONObject(cached);
        } catch (Exception e) {
            return null;
        }
    }

    static boolean post(Context c, String path, JSONObject body) {
        return PushService.post(prefs(c), path, body.toString());
    }

    static int offset(Context c, int wid) {
        return prefs(c).getInt("w" + wid + "_off", 0);
    }

    static void setOffset(Context c, int wid, int off) {
        prefs(c).edit().putInt("w" + wid + "_off", off).apply();
    }

    static String dateStr(int offset) {
        java.util.Calendar cal = java.util.Calendar.getInstance();
        cal.add(java.util.Calendar.DAY_OF_MONTH, offset);
        return new java.text.SimpleDateFormat("yyyy-MM-dd", java.util.Locale.US).format(cal.getTime());
    }

    static String dayLabel(int offset) {
        if (offset == 0) {
            return "Idag";
        }
        if (offset == 1) {
            return "Imorgon";
        }
        if (offset == -1) {
            return "Igår";
        }
        java.util.Calendar cal = java.util.Calendar.getInstance();
        cal.add(java.util.Calendar.DAY_OF_MONTH, offset);
        return new java.text.SimpleDateFormat("EEE d/M", new java.util.Locale("sv")).format(cal.getTime());
    }

    static String person(Context c, int widgetId) {
        return prefs(c).getString("w" + widgetId + "_person", "");
    }

    static String kinds(Context c, int widgetId, String def) {
        return prefs(c).getString("w" + widgetId + "_kinds", def);
    }
}
