package se.navet.familjetavlan;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.widget.RemoteViews;

/** Gemensam bas för Familjetavlans tre widgets. */
public abstract class FtWidget extends AppWidgetProvider {
    static final String ACT_REFRESH = "se.navet.familjetavlan.WIDGET_REFRESH";
    static final String ACT_ITEM = "se.navet.familjetavlan.WIDGET_ITEM";
    static final String ACT_NAV = "se.navet.familjetavlan.WIDGET_NAV";

    abstract String title();

    abstract String defaultKinds();

    boolean canCompose() {
        return false;
    }

    boolean canNav() {
        return false;
    }

    static final Class<?>[] ALL = {ChoresWidget.class, MessagesWidget.class, CardsWidget.class};

    static int mutableFlag() {
        return Build.VERSION.SDK_INT >= 31 ? PendingIntent.FLAG_MUTABLE : 0;
    }

    @Override
    public void onUpdate(Context ctx, AppWidgetManager mgr, int[] ids) {
        for (int id : ids) {
            mgr.updateAppWidget(id, build(ctx, id));
        }
        mgr.notifyAppWidgetViewDataChanged(ids, R.id.list);
    }

    @Override
    public void onDeleted(Context ctx, int[] ids) {
        android.content.SharedPreferences.Editor e = WidgetApi.prefs(ctx).edit();
        for (int id : ids) {
            e.remove("w" + id + "_person").remove("w" + id + "_kinds");
        }
        e.apply();
    }

    RemoteViews build(Context ctx, int id) {
        RemoteViews rv = new RemoteViews(ctx.getPackageName(), R.layout.widget_list);
        int off = canNav() ? WidgetApi.offset(ctx, id) : 0;
        rv.setTextViewText(R.id.title, canNav() ? title() + " · " + WidgetApi.dayLabel(off) : title());
        if (canNav()) {
            rv.setViewVisibility(R.id.btn_prev, android.view.View.VISIBLE);
            rv.setViewVisibility(R.id.btn_next, android.view.View.VISIBLE);
            rv.setOnClickPendingIntent(R.id.btn_prev, navIntent(ctx, id, -1, false));
            rv.setOnClickPendingIntent(R.id.btn_next, navIntent(ctx, id, 1, false));
            rv.setOnClickPendingIntent(R.id.title, off != 0 ? navIntent(ctx, id, 0, true) : PushService.openApp(ctx));
        } else {
            rv.setOnClickPendingIntent(R.id.title, PushService.openApp(ctx));
        }

        Intent svc = new Intent(ctx, WidgetListService.class);
        svc.putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, id);
        svc.putExtra("kinds", WidgetApi.kinds(ctx, id, defaultKinds()));
        svc.setData(Uri.parse(svc.toUri(Intent.URI_INTENT_SCHEME)));
        rv.setRemoteAdapter(R.id.list, svc);
        rv.setEmptyView(R.id.list, R.id.empty);

        Intent tpl = new Intent(ctx, WidgetActionReceiver.class);
        tpl.setAction(ACT_ITEM);
        tpl.putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, id);
        tpl.setData(Uri.parse("ft://item/" + id));
        rv.setPendingIntentTemplate(R.id.list, PendingIntent.getBroadcast(ctx, id, tpl, PendingIntent.FLAG_UPDATE_CURRENT | mutableFlag()));

        Intent rf = new Intent(ctx, WidgetActionReceiver.class);
        rf.setAction(ACT_REFRESH);
        rf.setData(Uri.parse("ft://refresh/" + id));
        rv.setOnClickPendingIntent(R.id.btn_refresh, PendingIntent.getBroadcast(ctx, id, rf, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE));

        if (canCompose()) {
            Intent ci = new Intent(ctx, ComposeActivity.class);
            ci.putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, id);
            ci.setData(Uri.parse("ft://compose/" + id));
            ci.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            rv.setViewVisibility(R.id.btn_add, android.view.View.VISIBLE);
            rv.setOnClickPendingIntent(R.id.btn_add, PendingIntent.getActivity(ctx, id, ci, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE));
        }
        return rv;
    }

    static PendingIntent navIntent(Context ctx, int id, int delta, boolean reset) {
        Intent n = new Intent(ctx, WidgetActionReceiver.class);
        n.setAction(ACT_NAV);
        n.putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, id);
        n.putExtra("delta", delta);
        n.putExtra("reset", reset);
        n.setData(Uri.parse("ft://nav/" + id + "/" + delta + (reset ? "r" : "")));
        return PendingIntent.getBroadcast(ctx, id * 10 + delta + 5, n, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    /** Hämtar om data för alla widgets (efter åtgärd, push eller knapptryck). */
    static void refreshAll(Context ctx) {
        AppWidgetManager mgr = AppWidgetManager.getInstance(ctx);
        for (Class<?> k : ALL) {
            int[] ids = mgr.getAppWidgetIds(new ComponentName(ctx, k));
            if (ids != null && ids.length > 0) {
                mgr.notifyAppWidgetViewDataChanged(ids, R.id.list);
            }
        }
    }
}
