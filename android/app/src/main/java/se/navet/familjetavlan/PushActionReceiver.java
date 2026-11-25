package se.navet.familjetavlan;

import android.app.NotificationManager;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;

import org.json.JSONObject;

/** Knapptryck i en notis (Klar / Fixar det / Uppfattat) skickas till servern. */
public class PushActionReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(final Context ctx, final Intent in) {
        final String person = in.getStringExtra("person");
        final String action = in.getStringExtra("action");
        final int nid = in.getIntExtra("nid", 0);
        final PendingResult pr = goAsync();
        new Thread(new Runnable() {
            @Override
            public void run() {
                try {
                    SharedPreferences sp = ctx.getSharedPreferences(MainActivity.PREFS, Context.MODE_PRIVATE);
                    JSONObject o = new JSONObject();
                    o.put("person", person);
                    o.put("action", action);
                    PushService.post(sp, "/api/push/action", o.toString());
                    ((NotificationManager) ctx.getSystemService(Context.NOTIFICATION_SERVICE)).cancel(nid);
                } catch (Exception ignored) {
                } finally {
                    pr.finish();
                }
            }
        }).start();
    }
}
