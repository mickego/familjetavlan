package se.navet.familjetavlan;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.content.DialogInterface;
import android.content.Intent;
import android.app.PendingIntent;
import android.content.SharedPreferences;
import android.content.pm.PackageInstaller;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.OutputStream;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;

/** Söker efter ny version av appen bland GitHub Releases och hjälper till att installera den. */
public class UpdateCheck {
    static final String TAG_PREFIX = "familjetavlan-v";

    static class Result {
        int latest;
        String tag = "", apkUrl = "", err = "";
    }

    static int current(Context c) {
        try {
            return c.getPackageManager().getPackageInfo(c.getPackageName(), 0).versionCode;
        } catch (Exception e) {
            return 0;
        }
    }

    static String repoOf(Context c) {
        String r = c.getSharedPreferences(MainActivity.PREFS, Context.MODE_PRIVATE).getString("ghrepo", "").trim();
        r = r.replace("https://github.com/", "").replace("http://github.com/", "");
        while (r.endsWith("/")) {
            r = r.substring(0, r.length() - 1);
        }
        return r;
    }

    static String tokenOf(Context c) {
        return c.getSharedPreferences(MainActivity.PREFS, Context.MODE_PRIVATE).getString("ghtoken", "").trim();
    }

    static HttpURLConnection open(String url, String token, String accept) throws Exception {
        HttpURLConnection h = (HttpURLConnection) new URL(url).openConnection();
        h.setConnectTimeout(8000);
        h.setReadTimeout(20000);
        h.setRequestProperty("Accept", accept);
        h.setRequestProperty("User-Agent", "Familjetavlan-Android");
        if (!token.isEmpty()) {
            h.setRequestProperty("Authorization", "Bearer " + token);
        }
        return h;
    }

    /** Hämtar senaste release (nätverk – anropas från bakgrundstråd). */
    static Result fetch(Context c) {
        Result res = new Result();
        String repo = repoOf(c);
        if (!repo.matches("[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")) {
            res.err = "Fyll i GitHub-förråd som användare/repo";
            return res;
        }
        try {
            HttpURLConnection h = open("https://api.github.com/repos/" + repo + "/releases?per_page=15", tokenOf(c), "application/vnd.github+json");
            int code = h.getResponseCode();
            if (code != 200) {
                res.err = (code == 404 || code == 401) ? "Hittade inte förrådet. Är det privat? Fyll då i en GitHub-token (läsrätt)." : "GitHub svarade " + code;
                h.disconnect();
                return res;
            }
            BufferedReader r = new BufferedReader(new InputStreamReader(h.getInputStream(), "UTF-8"));
            StringBuilder sb = new StringBuilder();
            String ln;
            while ((ln = r.readLine()) != null) {
                sb.append(ln);
            }
            r.close();
            h.disconnect();
            JSONArray arr = new JSONArray(sb.toString());
            for (int i = 0; i < arr.length(); i++) {
                JSONObject o = arr.getJSONObject(i);
                String tag = o.optString("tag_name");
                if (!tag.startsWith(TAG_PREFIX) || o.optBoolean("draft")) {
                    continue;
                }
                int n;
                try {
                    n = Integer.parseInt(tag.substring(TAG_PREFIX.length()));
                } catch (Exception e) {
                    continue;
                }
                JSONArray as = o.optJSONArray("assets");
                String url = "";
                for (int j = 0; as != null && j < as.length(); j++) {
                    JSONObject a = as.getJSONObject(j);
                    if (a.optString("name").toLowerCase().endsWith(".apk")) {
                        url = tokenOf(c).isEmpty() ? a.optString("browser_download_url") : a.optString("url");
                        break;
                    }
                }
                if (!url.isEmpty()) {
                    res.latest = n;
                    res.tag = tag;
                    res.apkUrl = url;
                    return res;
                }
            }
            res.err = "Hittade ingen app-fil i förrådets releaser";
        } catch (Exception e) {
            res.err = "Kunde inte nå GitHub: " + e.getMessage();
        }
        return res;
    }

    static boolean isNewer(Context c, Result r) {
        return r.err.isEmpty() && r.latest > current(c);
    }

    /** Dialog: ny version finns. */
    static void prompt(final Activity a, final Result r) {
        if (a.isFinishing()) {
            return;
        }
        new AlertDialog.Builder(a)
                .setTitle("Ny version finns")
                .setMessage("Version " + r.latest + " finns (du har " + current(a) + "). Hämta och installera?")
                .setNegativeButton("Senare", null)
                .setPositiveButton("Uppdatera", new DialogInterface.OnClickListener() {
                    @Override
                    public void onClick(DialogInterface d, int w) {
                        download(a, r);
                    }
                })
                .show();
    }

    static void download(final Activity a, final Result r) {
        if (Build.VERSION.SDK_INT >= 26 && !a.getPackageManager().canRequestPackageInstalls()) {
            Toast.makeText(a, "Tillåt installation från den här appen och försök igen", Toast.LENGTH_LONG).show();
            a.startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + a.getPackageName())));
            return;
        }
        Toast.makeText(a, "Hämtar uppdatering…", Toast.LENGTH_LONG).show();
        final Context app = a.getApplicationContext();
        final String token = tokenOf(a);
        new Thread(new Runnable() {
            @Override
            public void run() {
                String err = "";
                try {
                    // Första svaret kan vara en omdirigering till fillagring; den följs utan token.
                    HttpURLConnection h = open(r.apkUrl, token, "application/octet-stream");
                    h.setInstanceFollowRedirects(false);
                    int code = h.getResponseCode();
                    if (code >= 300 && code < 400) {
                        String loc = h.getHeaderField("Location");
                        h.disconnect();
                        h = open(loc, "", "application/octet-stream");
                        code = h.getResponseCode();
                    }
                    if (code != 200) {
                        throw new Exception("Hämtning gav " + code);
                    }
                    PackageInstaller pi = app.getPackageManager().getPackageInstaller();
                    PackageInstaller.SessionParams sp = new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
                    int sid = pi.createSession(sp);
                    PackageInstaller.Session ses = pi.openSession(sid);
                    InputStream in = h.getInputStream();
                    OutputStream out = ses.openWrite("familjetavlan", 0, -1);
                    byte[] buf = new byte[65536];
                    int n;
                    while ((n = in.read(buf)) > 0) {
                        out.write(buf, 0, n);
                    }
                    ses.fsync(out);
                    out.close();
                    in.close();
                    h.disconnect();
                    Intent i = new Intent(app, InstallReceiver.class);
                    i.setAction("se.navet.familjetavlan.INSTALL_DONE");
                    int fl = PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 31 ? PendingIntent.FLAG_MUTABLE : 0);
                    PendingIntent pend = PendingIntent.getBroadcast(app, sid, i, fl);
                    ses.commit(pend.getIntentSender());
                    ses.close();
                } catch (Exception e) {
                    err = e.getMessage() == null ? e.toString() : e.getMessage();
                }
                if (!err.isEmpty()) {
                    final String fe = err;
                    a.runOnUiThread(new Runnable() {
                        @Override
                        public void run() {
                            Toast.makeText(a, "Uppdateringen misslyckades: " + fe, Toast.LENGTH_LONG).show();
                        }
                    });
                }
            }
        }).start();
    }

    /** Tyst kontroll vid appstart: högst var 6:e timme, bara om förråd är angivet. */
    static void autoCheck(final Activity a) {
        final SharedPreferences sp = a.getSharedPreferences(MainActivity.PREFS, Context.MODE_PRIVATE);
        if (repoOf(a).isEmpty() || !sp.getBoolean("autoupd", true)) {
            return;
        }
        if (System.currentTimeMillis() - sp.getLong("updLast", 0) < 6L * 3600 * 1000) {
            return;
        }
        new Thread(new Runnable() {
            @Override
            public void run() {
                final Result r = fetch(a);
                sp.edit().putLong("updLast", System.currentTimeMillis()).apply();
                if (isNewer(a, r)) {
                    a.runOnUiThread(new Runnable() {
                        @Override
                        public void run() {
                            prompt(a, r);
                        }
                    });
                }
            }
        }).start();
    }
}
