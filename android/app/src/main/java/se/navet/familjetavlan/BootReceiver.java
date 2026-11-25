package se.navet.familjetavlan;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Startar notistjänsten igen efter omstart om appnotiser är påslagna. */
public class BootReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context ctx, Intent in) {
        String p = ctx.getSharedPreferences(MainActivity.PREFS, Context.MODE_PRIVATE).getString("pushPerson", "");
        if (p != null && !p.isEmpty()) {
            PushService.start(ctx);
        }
    }
}
