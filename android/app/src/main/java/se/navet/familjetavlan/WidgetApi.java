package se.navet.familjetavlan;

import android.content.Context;
import android.content.SharedPreferences;

import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;

/** Hämtar och skickar data för startskärmswidgets. */
public class WidgetApi {
    static SharedPreferences prefs(Context c) {
        return c.getSharedPreferences(MainActivity.PREFS, Context.MODE_PRIVATE);
    }

    /** Hämtar /api/widget från första adress som svarar, annars senast sparade svar. */
    static JSONObject load(Context c) {
        SharedPreferences sp = prefs(c);
        String pin = sp.getString("pin", "").trim();
        String[] bases = {PushService.normalize(sp.getString("url", "")), PushService.normalize(sp.getString("url2", ""))};
        for (String base : bases) {
            if (base.isEmpty()) {
                continue;
            }
            try {
                HttpURLConnection h = PushService.open(base, "/api/widget", pin, 8000);
                if (h.getResponseCode() == 200) {
                    BufferedReader r = new BufferedReader(new InputStreamReader(h.getInputStream(), "UTF-8"));
                    StringBuilder sb = new StringBuilder();
                    String ln;
                    while ((ln = r.readLine()) != null) {
                        sb.append(ln);
                    }
                    r.close();
                    h.disconnect();
                    sp.edit().putString("widgetCache", sb.toString()).apply();
                    return new JSONObject(sb.toString());
                }
                h.disconnect();
            } catch (Exception ignored) {
            }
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

    static String person(Context c, int widgetId) {
        return prefs(c).getString("w" + widgetId + "_person", "");
    }

    static String kinds(Context c, int widgetId, String def) {
        return prefs(c).getString("w" + widgetId + "_kinds", def);
    }
}
