package se.navet.familjetavlan;

import android.app.Activity;
import android.appwidget.AppWidgetManager;
import android.os.Bundle;
import android.view.View;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONObject;

/** Litet fönster för att skicka ett meddelande direkt från widgeten. */
public class ComposeActivity extends Activity {
    private int dp(int v) {
        return (int) (v * getResources().getDisplayMetrics().density);
    }

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        final int wid = getIntent().getIntExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, 0);
        final String me = WidgetApi.person(this, wid);
        LinearLayout l = new LinearLayout(this);
        l.setOrientation(LinearLayout.VERTICAL);
        l.setPadding(dp(20), dp(16), dp(20), dp(12));
        TextView t = new TextView(this);
        t.setText("Nytt meddelande");
        t.setTextSize(18);
        l.addView(t);
        final EditText et = new EditText(this);
        et.setHint("Skriv något till familjen…");
        et.setMinLines(2);
        l.addView(et);
        final CheckBox urgent = new CheckBox(this);
        urgent.setText("Brådskande (kräver att man noterar)");
        l.addView(urgent);
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        Button cancel = new Button(this);
        cancel.setText("Avbryt");
        cancel.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                finish();
            }
        });
        Button send = new Button(this);
        send.setText("Skicka");
        send.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(final View v) {
                final String txt = et.getText().toString().trim();
                if (txt.isEmpty()) {
                    return;
                }
                v.setEnabled(false);
                final boolean u = urgent.isChecked();
                new Thread(new Runnable() {
                    @Override
                    public void run() {
                        boolean ok = false;
                        try {
                            JSONObject o = new JSONObject();
                            o.put("kind", u ? "urgent" : "note").put("text", txt).put("from", me).put("to", new org.json.JSONArray());
                            ok = WidgetApi.post(ComposeActivity.this, "/api/messages", o);
                        } catch (Exception ignored) {
                        }
                        final boolean fok = ok;
                        FtWidget.refreshAll(ComposeActivity.this);
                        runOnUiThread(new Runnable() {
                            @Override
                            public void run() {
                                Toast.makeText(ComposeActivity.this, fok ? "Skickat" : "Gick inte att skicka", Toast.LENGTH_SHORT).show();
                                if (fok) {
                                    finish();
                                } else {
                                    v.setEnabled(true);
                                }
                            }
                        });
                    }
                }).start();
            }
        });
        row.addView(cancel);
        row.addView(send);
        l.addView(row);
        setContentView(l);
        getWindow().setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_STATE_VISIBLE);
    }
}
