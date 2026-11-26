package se.navet.familjetavlan;

import android.app.Activity;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProviderInfo;
import android.content.Intent;
import android.os.Bundle;
import android.view.View;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.LinearLayout;
import android.widget.RadioButton;
import android.widget.RadioGroup;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;

/** Val av person (och för kortwidgeten: vilka kort) när en widget läggs till eller ändras. */
public class WidgetConfigActivity extends Activity {
    private int wid;
    private RadioGroup group;
    private TextView hint;
    private final List<String> ids = new ArrayList<>();
    private final List<CheckBox> kindBoxes = new ArrayList<>();
    private final String[][] KINDS = {{"chores", "Sysslor idag"}, {"messages", "Meddelanden"}, {"shopping", "Inköpslista"}, {"meals", "Middag (kommande dagar)"}, {"events", "Kommande händelser"}, {"coins", "Mynt"}, {"lists", "Egna listor"}, {"numbers", "Viktiga nummer"}};
    private boolean cards;

    private int dp(int v) {
        return (int) (v * getResources().getDisplayMetrics().density);
    }

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        setResult(RESULT_CANCELED);
        wid = getIntent().getIntExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, AppWidgetManager.INVALID_APPWIDGET_ID);
        if (wid == AppWidgetManager.INVALID_APPWIDGET_ID) {
            finish();
            return;
        }
        AppWidgetProviderInfo info = AppWidgetManager.getInstance(this).getAppWidgetInfo(wid);
        cards = info != null && info.provider.getClassName().endsWith("CardsWidget");

        ScrollView sv = new ScrollView(this);
        LinearLayout l = new LinearLayout(this);
        l.setOrientation(LinearLayout.VERTICAL);
        l.setPadding(dp(20), dp(24), dp(20), dp(24));
        sv.addView(l);

        TextView t = new TextView(this);
        t.setText("Widget – inställningar");
        t.setTextSize(20);
        l.addView(t);

        if (cards) {
            TextView k = new TextView(this);
            k.setText("\nVilka kort ska visas?");
            l.addView(k);
            String cur = WidgetApi.kinds(this, wid, "chores,messages");
            for (String[] kd : KINDS) {
                CheckBox cb = new CheckBox(this);
                cb.setText(kd[1]);
                cb.setTag(kd[0]);
                cb.setChecked(("," + cur + ",").contains("," + kd[0] + ","));
                kindBoxes.add(cb);
                l.addView(cb);
            }
        }

        TextView p = new TextView(this);
        p.setText("\nVem är du? (används när du bockar av sysslor och noterar meddelanden)");
        l.addView(p);
        group = new RadioGroup(this);
        l.addView(group);
        hint = new TextView(this);
        hint.setText("Hämtar personer…");
        l.addView(hint);

        Button save = new Button(this);
        save.setText("Spara");
        save.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                save();
            }
        });
        l.addView(save);
        setContentView(sv);

        new Thread(new Runnable() {
            @Override
            public void run() {
                final JSONObject d = WidgetApi.load(WidgetConfigActivity.this);
                runOnUiThread(new Runnable() {
                    @Override
                    public void run() {
                        fill(d);
                    }
                });
            }
        }).start();
    }

    private void fill(JSONObject d) {
        JSONArray a = d == null ? null : d.optJSONArray("people");
        if (a == null || a.length() == 0) {
            hint.setText("Hittade inga personer.\n" + WidgetApi.lastErr + "\nKontrollera adress och PIN i appens inställningar och att tillägget är uppdaterat, försök sedan igen.");
            return;
        }
        hint.setText("");
        String cur = WidgetApi.person(this, wid);
        for (int i = 0; i < a.length(); i++) {
            JSONObject o = a.optJSONObject(i);
            RadioButton rb = new RadioButton(this);
            rb.setId(View.generateViewId());
            rb.setText(o.optString("emoji") + " " + o.optString("name"));
            group.addView(rb);
            ids.add(o.optString("id"));
            if (o.optString("id").equals(cur) || (cur.isEmpty() && i == 0)) {
                rb.setChecked(true);
            }
        }
    }

    private void save() {
        String person = "";
        int sel = group.getCheckedRadioButtonId();
        for (int i = 0; i < group.getChildCount(); i++) {
            if (group.getChildAt(i).getId() == sel && i < ids.size()) {
                person = ids.get(i);
            }
        }
        android.content.SharedPreferences.Editor e = WidgetApi.prefs(this).edit();
        e.putString("w" + wid + "_person", person);
        if (cards) {
            StringBuilder sb = new StringBuilder();
            for (CheckBox cb : kindBoxes) {
                if (cb.isChecked()) {
                    sb.append(sb.length() > 0 ? "," : "").append(cb.getTag());
                }
            }
            if (sb.length() == 0) {
                sb.append("chores");
            }
            e.putString("w" + wid + "_kinds", sb.toString());
        }
        e.apply();
        AppWidgetManager mgr = AppWidgetManager.getInstance(this);
        FtWidget w = cards ? new CardsWidget() : (getProvider().endsWith("MessagesWidget") ? new MessagesWidget() : new ChoresWidget());
        mgr.updateAppWidget(wid, w.build(this, wid));
        mgr.notifyAppWidgetViewDataChanged(wid, R.id.list);
        Intent r = new Intent();
        r.putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, wid);
        setResult(RESULT_OK, r);
        finish();
    }

    private String getProvider() {
        AppWidgetProviderInfo info = AppWidgetManager.getInstance(this).getAppWidgetInfo(wid);
        return info == null ? "" : info.provider.getClassName();
    }
}
