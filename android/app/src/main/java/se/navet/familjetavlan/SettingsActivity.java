package se.navet.familjetavlan;

import android.app.Activity;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.os.Bundle;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

/** Enkel inställningsvy (byggd i kod så att den fungerar med fjärrkontroll på TV). */
public class SettingsActivity extends Activity {

    private EditText url;
    private EditText url2;
    private EditText pin;
    private CheckBox keep;
    private CheckBox full;
    private TextView status;
    private EditText repo, token;
    private CheckBox autoupd;
    private SharedPreferences sp;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        sp = getSharedPreferences(MainActivity.PREFS, MODE_PRIVATE);

        ScrollView sv = new ScrollView(this);
        sv.setBackgroundColor(Color.parseColor("#f5f1ea"));
        LinearLayout l = new LinearLayout(this);
        l.setOrientation(LinearLayout.VERTICAL);
        int p = dp(24);
        l.setPadding(p, p, p, p);
        sv.addView(l, new ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        TextView t = new TextView(this);
        t.setText("🏠 Familjetavlan");
        t.setTextSize(26);
        t.setTextColor(Color.parseColor("#27221d"));
        l.addView(t);

        TextView hint = new TextView(this);
        hint.setText("Ange adressen till tillägget i Home Assistant, t.ex. http://192.168.1.50:8765\n"
                + "Appen provar den lokala adressen först och därefter den externa.");
        hint.setTextColor(Color.parseColor("#8b8279"));
        hint.setPadding(0, dp(8), 0, dp(16));
        l.addView(hint);

        url = field(l, "Lokal adress (hemma)", sp.getString("url", ""), false);
        url2 = field(l, "Extern adress (valfri, t.ex. via VPN/tunnel)", sp.getString("url2", ""), false);
        pin = field(l, "PIN-kod (om du satt en i tillägget)", sp.getString("pin", ""), true);

        repo = field(l, "GitHub-förråd för uppdateringar (användare/repo)", sp.getString("ghrepo", ""), false);
        token = field(l, "GitHub-token (behövs om förrådet är privat – endast läsrätt)", sp.getString("ghtoken", ""), true);
        autoupd = new CheckBox(this);
        autoupd.setTextColor(Color.parseColor("#27221d"));
        autoupd.setText("Sök efter ny version automatiskt vid start");
        autoupd.setChecked(sp.getBoolean("autoupd", true));
        l.addView(autoupd);
        Button upd = new Button(this);
        upd.setText("Sök uppdatering nu");
        upd.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                checkUpdate();
            }
        });
        l.addView(upd);

        keep = new CheckBox(this);
        keep.setTextColor(Color.parseColor("#27221d"));
        keep.setText("Håll skärmen tänd");
        keep.setChecked(sp.getBoolean("keep", true));
        l.addView(keep);
        full = new CheckBox(this);
        full.setTextColor(Color.parseColor("#27221d"));
        full.setText("Helskärm (dölj statusfält och knappar)");
        full.setChecked(sp.getBoolean("full", false));
        l.addView(full);

        status = new TextView(this);
        status.setPadding(0, dp(12), 0, dp(12));
        status.setTextColor(Color.parseColor("#27221d"));
        l.addView(status);

        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.END);
        Button test = new Button(this);
        test.setText("Testa");
        test.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                test();
            }
        });
        Button save = new Button(this);
        save.setText("Spara");
        save.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                save();
            }
        });
        Button cancel = new Button(this);
        cancel.setText("Avbryt");
        cancel.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                finish();
            }
        });
        row.addView(cancel);
        row.addView(test);
        row.addView(save);
        l.addView(row);

        setContentView(sv);
    }

    private EditText field(LinearLayout parent, String label, String value, boolean secret) {
        TextView tv = new TextView(this);
        tv.setText(label);
        tv.setTextColor(Color.parseColor("#8b8279"));
        tv.setPadding(0, dp(10), 0, 0);
        parent.addView(tv);
        EditText e = new EditText(this);
        e.setSingleLine(true);
        e.setText(value);
        e.setTextColor(Color.parseColor("#27221d"));
        if (secret) {
            e.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        } else {
            e.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        }
        parent.addView(e);
        return e;
    }

    private void save() {
        sp.edit()
                .putString("url", url.getText().toString().trim())
                .putString("url2", url2.getText().toString().trim())
                .putString("pin", pin.getText().toString().trim())
                .putString("ghrepo", repo.getText().toString().trim())
                .putString("ghtoken", token.getText().toString().trim())
                .putBoolean("autoupd", autoupd.isChecked())
                .putBoolean("keep", keep.isChecked())
                .putBoolean("full", full.isChecked())
                .putBoolean("dirty", true)
                .apply();
        finish();
    }

    private void checkUpdate() {
        sp.edit().putString("ghrepo", repo.getText().toString().trim()).putString("ghtoken", token.getText().toString().trim()).apply();
        status.setText("Söker uppdatering…");
        new Thread(new Runnable() {
            @Override
            public void run() {
                final UpdateCheck.Result r = UpdateCheck.fetch(SettingsActivity.this);
                runOnUiThread(new Runnable() {
                    @Override
                    public void run() {
                        if (!r.err.isEmpty()) {
                            status.setText(r.err);
                        } else if (UpdateCheck.isNewer(SettingsActivity.this, r)) {
                            status.setText("Ny version " + r.latest + " finns (du har " + UpdateCheck.current(SettingsActivity.this) + ")");
                            UpdateCheck.prompt(SettingsActivity.this, r);
                        } else {
                            status.setText("Du har senaste versionen (" + UpdateCheck.current(SettingsActivity.this) + ")");
                        }
                    }
                });
            }
        }).start();
    }

    private void test() {
        final String a = MainActivity.normalize(url.getText().toString());
        final String b = MainActivity.normalize(url2.getText().toString());
        status.setText("Testar…");
        new Thread(new Runnable() {
            @Override
            public void run() {
                final String ra = a.isEmpty() ? "" : "Lokal: " + (MainActivity.reachable(a) ? "✅ svarar" : "❌ svarar inte");
                final String rb = b.isEmpty() ? "" : "Extern: " + (MainActivity.reachable(b) ? "✅ svarar" : "❌ svarar inte");
                runOnUiThread(new Runnable() {
                    @Override
                    public void run() {
                        status.setText((ra + "\n" + rb).trim());
                    }
                });
            }
        }).start();
    }

    private int dp(int v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }
}
