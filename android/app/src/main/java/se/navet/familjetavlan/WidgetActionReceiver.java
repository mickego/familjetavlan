package se.navet.familjetavlan;

import android.appwidget.AppWidgetManager;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.widget.Toast;

import org.json.JSONObject;

import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

/** Tryck i en widget: bocka av syssla, ångra, notera meddelande, uppdatera eller öppna appen. */
public class WidgetActionReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(final Context ctx, final Intent in) {
        String a = in.getAction();
        if (FtWidget.ACT_REFRESH.equals(a)) {
            FtWidget.refreshAll(ctx);
            return;
        }
        if (FtWidget.ACT_NAV.equals(a)) {
            int w = in.getIntExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, 0);
            int off = in.getBooleanExtra("reset", false) ? 0 : Math.max(-7, Math.min(14, WidgetApi.offset(ctx, w) + in.getIntExtra("delta", 0)));
            WidgetApi.setOffset(ctx, w, off);
            AppWidgetManager mgr = AppWidgetManager.getInstance(ctx);
            mgr.updateAppWidget(w, new ChoresWidget().build(ctx, w));
            mgr.notifyAppWidgetViewDataChanged(w, R.id.list);
            return;
        }
        if (!FtWidget.ACT_ITEM.equals(a)) {
            return;
        }
        final String act = in.getStringExtra("act");
        final String id = in.getStringExtra("id");
        final String slot = in.getStringExtra("slot") == null ? "" : in.getStringExtra("slot");
        final String dateX = in.getStringExtra("date");
        final int wid = in.getIntExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, 0);
        if ("dial".equals(act)) {
            Intent d = new Intent(Intent.ACTION_DIAL, android.net.Uri.parse("tel:" + (in.getStringExtra("extra") == null ? "" : in.getStringExtra("extra"))));
            d.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            ctx.startActivity(d);
            return;
        }
        if (act == null || "open".equals(act) || id == null || id.isEmpty()) {
            Intent o = new Intent(ctx, MainActivity.class);
            o.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
            ctx.startActivity(o);
            return;
        }
        final String me = WidgetApi.person(ctx, wid);
        if (me.isEmpty()) {
            Toast.makeText(ctx, "Välj person: håll in widgeten och välj Inställningar", Toast.LENGTH_LONG).show();
            return;
        }
        final PendingResult pr = goAsync();
        new Thread(new Runnable() {
            @Override
            public void run() {
                boolean ok = false;
                try {
                    String today = (dateX == null || dateX.isEmpty()) ? new SimpleDateFormat("yyyy-MM-dd", Locale.US).format(new Date()) : dateX;
                    JSONObject o = new JSONObject();
                    if ("done".equals(act)) {
                        o.put("by", me).put("slot", slot).put("date", today);
                        ok = WidgetApi.post(ctx, "/api/chores/" + id + "/done", o);
                    } else if ("undo".equals(act)) {
                        o.put("slot", slot).put("date", today);
                        ok = WidgetApi.post(ctx, "/api/chores/" + id + "/undo", o);
                    } else if ("ack".equals(act)) {
                        o.put("by", me);
                        ok = WidgetApi.post(ctx, "/api/messages/" + id + "/ack", o);
                    }
                } catch (Exception ignored) {
                }
                final boolean fok = ok;
                FtWidget.refreshAll(ctx);
                if (!fok) {
                    new android.os.Handler(android.os.Looper.getMainLooper()).post(new Runnable() {
                        @Override
                        public void run() {
                            Toast.makeText(ctx, "Gick inte att nå Familjetavlan", Toast.LENGTH_SHORT).show();
                        }
                    });
                }
                pr.finish();
            }
        }).start();
    }
}
