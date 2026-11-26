package se.navet.familjetavlan;

import android.appwidget.AppWidgetManager;
import android.content.Context;
import android.content.Intent;
import android.graphics.Color;
import android.text.SpannableString;
import android.text.style.StrikethroughSpan;
import android.widget.RemoteViews;
import android.widget.RemoteViewsService;

import org.json.JSONArray;
import org.json.JSONObject;

import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;
import java.util.Locale;

public class WidgetListService extends RemoteViewsService {
    @Override
    public RemoteViewsFactory onGetViewFactory(Intent intent) {
        return new Factory(getApplicationContext(), intent.getIntExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, 0), intent.getStringExtra("kinds"));
    }

    static class Row {
        String mark = "", text = "", side = "", act = "open", id = "", slot = "", extra = "", date = "";
        boolean header, done, late, muted;
    }

    static class Factory implements RemoteViewsFactory {
        final Context ctx;
        final int wid;
        final String kinds;
        final List<Row> rows = new ArrayList<>();

        Factory(Context c, int wid, String kinds) {
            this.ctx = c;
            this.wid = wid;
            this.kinds = kinds == null ? "" : kinds;
        }

        @Override
        public void onCreate() {
        }

        @Override
        public void onDestroy() {
        }

        @Override
        public void onDataSetChanged() {
            List<Row> out = new ArrayList<>();
            try {
                int off = WidgetApi.offset(ctx, wid);
                JSONObject d = WidgetApi.load(ctx, off == 0 ? "" : WidgetApi.dateStr(off));
                if (d != null) {
                    build(d, out);
                } else {
                    Row r = new Row();
                    r.text = "Kunde inte hämta – kolla adress i appen";
                    r.muted = true;
                    out.add(r);
                }
            } catch (Exception e) {
                Row r = new Row();
                r.text = "Fel: " + e.getMessage();
                r.muted = true;
                out.add(r);
            }
            synchronized (rows) {
                rows.clear();
                rows.addAll(out);
            }
        }

        static String nameOf(JSONArray people, String id) {
            for (int i = 0; people != null && i < people.length(); i++) {
                JSONObject p = people.optJSONObject(i);
                if (p != null && id.equals(p.optString("id"))) {
                    return p.optString("name");
                }
            }
            return "";
        }

        static Row header(String t) {
            Row r = new Row();
            r.header = true;
            r.text = t;
            return r;
        }

        void build(JSONObject d, List<Row> out) {
            String me = WidgetApi.person(ctx, wid);
            JSONArray people = d.optJSONArray("people");
            boolean multi = kinds.split(",").length > 1;
            int off = WidgetApi.offset(ctx, wid);
            String dstr = WidgetApi.dateStr(off);
            for (String k : kinds.split(",")) {
                k = k.trim();
                if (k.equals("chores")) {
                    JSONArray a = d.optJSONArray("chores");
                    List<Row> todo = new ArrayList<>(), done = new ArrayList<>();
                    for (int i = 0; a != null && i < a.length(); i++) {
                        JSONObject c = a.optJSONObject(i);
                        if (c == null) {
                            continue;
                        }
                        String p = c.isNull("person") ? "" : c.optString("person", "");
                        if (!me.isEmpty() && !p.isEmpty() && !p.equals(me)) {
                            continue;
                        }
                        Row r = new Row();
                        r.id = c.optString("id");
                        r.date = dstr;
                        r.slot = c.optString("slot", "");
                        r.text = c.optString("title");
                        boolean dn = c.optBoolean("done");
                        r.done = dn;
                        if (c.optBoolean("anytime")) {
                            r.mark = "○";
                            r.side = c.optInt("count") > 0 ? c.optInt("count") + "×" : "";
                            r.act = "done";
                            todo.add(r);
                            continue;
                        }
                        if (dn) {
                            r.mark = "✓";
                            r.act = "undo";
                            r.muted = true;
                            String by = c.isNull("by") ? "" : c.optString("by", "");
                            r.side = by.isEmpty() ? "" : nameOf(people, by);
                            done.add(r);
                        } else {
                            r.mark = "○";
                            r.act = "done";
                            r.late = c.optBoolean("late");
                            r.side = c.optString("time", "");
                            todo.add(r);
                        }
                    }
                    if (off > 0) {
                        for (Row x : todo) {
                            x.act = "open";
                        }
                        for (Row x : done) {
                            x.act = "open";
                        }
                    }
                    if (multi) {
                        out.add(header("Sysslor idag · " + done.size() + "/" + (todo.size() + done.size())));
                    }
                    out.addAll(todo);
                    out.addAll(done);
                    if (todo.isEmpty() && done.isEmpty() && !multi) {
                        Row r = new Row();
                        r.text = off == 0 ? "Inga sysslor idag 🎉" : "Inga sysslor den dagen";
                        r.muted = true;
                        out.add(r);
                    }
                } else if (k.equals("messages")) {
                    JSONArray a = d.optJSONArray("messages");
                    if (multi) {
                        out.add(header("Meddelanden"));
                    }
                    SimpleDateFormat hm = new SimpleDateFormat("d/M HH:mm", Locale.getDefault());
                    int n = 0;
                    for (int i = 0; a != null && i < a.length() && n < 8; i++) {
                        JSONObject m = a.optJSONObject(i);
                        if (m == null) {
                            continue;
                        }
                        boolean acked = m.optBoolean("acked");
                        JSONArray ackBy = m.optJSONArray("ack");
                        boolean mineAcked = false;
                        for (int j = 0; ackBy != null && j < ackBy.length(); j++) {
                            if (me.equals(ackBy.optString(j))) {
                                mineAcked = true;
                            }
                        }
                        Row r = new Row();
                        r.id = m.optString("id");
                        String from = nameOf(people, m.optString("from"));
                        r.text = (from.isEmpty() ? "" : from + ": ") + m.optString("text");
                        r.side = hm.format(new Date(m.optLong("ts") * 1000L));
                        boolean urgent = "urgent".equals(m.optString("kind"));
                        if (acked || mineAcked) {
                            r.mark = "✓";
                            r.muted = true;
                            r.act = "open";
                        } else {
                            r.mark = urgent ? "❗" : "●";
                            r.act = me.isEmpty() ? "open" : "ack";
                        }
                        out.add(r);
                        n++;
                    }
                    if (n == 0 && !multi) {
                        Row r = new Row();
                        r.text = "Inga meddelanden";
                        r.muted = true;
                        out.add(r);
                    }
                } else if (k.equals("shopping")) {
                    JSONArray a = d.optJSONArray("shopping");
                    out.add(header("Inköpslista" + (a != null ? " · " + a.length() : "")));
                    for (int i = 0; a != null && i < a.length() && i < 12; i++) {
                        Row r = new Row();
                        r.mark = "•";
                        r.text = a.optString(i);
                        out.add(r);
                    }
                } else if (k.equals("events")) {
                    JSONArray a = d.optJSONArray("events");
                    out.add(header("Kommande händelser"));
                    SimpleDateFormat in = new SimpleDateFormat("yyyy-MM-dd'T'HH:mm", Locale.US);
                    SimpleDateFormat in2 = new SimpleDateFormat("yyyy-MM-dd", Locale.US);
                    SimpleDateFormat outF = new SimpleDateFormat("EEE d/M HH:mm", new Locale("sv"));
                    SimpleDateFormat outD = new SimpleDateFormat("EEE d/M", new Locale("sv"));
                    for (int i = 0; a != null && i < a.length() && i < 8; i++) {
                        JSONObject e = a.optJSONObject(i);
                        Row r = new Row();
                        r.mark = "📅";
                        r.text = e.optString("title");
                        try {
                            r.side = e.optBoolean("allDay") ? outD.format(in2.parse(e.optString("start").substring(0, 10))) : outF.format(in.parse(e.optString("start")));
                        } catch (Exception ignored) {
                        }
                        out.add(r);
                    }
                    if (a == null || a.length() == 0) {
                        Row r = new Row();
                        r.text = "Inget på kalendern närmaste veckan";
                        r.muted = true;
                        out.add(r);
                    }
                } else if (k.equals("coins")) {
                    out.add(header("Mynt"));
                    for (int i = 0; people != null && i < people.length(); i++) {
                        JSONObject p = people.optJSONObject(i);
                        Row r = new Row();
                        r.mark = p.optString("emoji");
                        r.text = p.optString("name");
                        r.side = p.optInt("coins") + " 🪙";
                        out.add(r);
                    }
                } else if (k.equals("lists")) {
                    JSONArray a = d.optJSONArray("lists");
                    for (int i = 0; a != null && i < a.length(); i++) {
                        JSONObject l = a.optJSONObject(i);
                        out.add(header("📝 " + l.optString("title")));
                        JSONArray it = l.optJSONArray("items");
                        for (int j = 0; it != null && j < it.length(); j++) {
                            Row r = new Row();
                            r.mark = "•";
                            r.text = it.optString(j);
                            out.add(r);
                        }
                    }
                } else if (k.equals("numbers")) {
                    JSONArray a = d.optJSONArray("numbers");
                    out.add(header("Viktiga nummer"));
                    for (int i = 0; a != null && i < a.length(); i++) {
                        JSONObject n = a.optJSONObject(i);
                        Row r = new Row();
                        r.mark = "📞";
                        r.text = n.optString("title");
                        r.side = n.optString("phone");
                        r.act = "dial";
                        r.extra = n.optString("phone");
                        r.id = "dial";
                        out.add(r);
                    }
                } else if (k.equals("meals")) {
                    JSONArray a = d.optJSONArray("meals");
                    out.add(header("Middag"));
                    SimpleDateFormat in = new SimpleDateFormat("yyyy-MM-dd", Locale.US);
                    SimpleDateFormat dayF = new SimpleDateFormat("EEEE", new Locale("sv"));
                    for (int i = 0; a != null && i < a.length(); i++) {
                        JSONObject m = a.optJSONObject(i);
                        Row r = new Row();
                        r.mark = "🍽";
                        r.text = m.optString("dinner");
                        try {
                            r.side = dayF.format(in.parse(m.optString("date")));
                        } catch (Exception ignored) {
                        }
                        out.add(r);
                    }
                    if (a == null || a.length() == 0) {
                        Row r = new Row();
                        r.text = "Ingen middag planerad";
                        r.muted = true;
                        out.add(r);
                    }
                }
            }
        }

        @Override
        public int getCount() {
            synchronized (rows) {
                return rows.size();
            }
        }

        @Override
        public RemoteViews getViewAt(int i) {
            Row r;
            synchronized (rows) {
                if (i < 0 || i >= rows.size()) {
                    return null;
                }
                r = rows.get(i);
            }
            RemoteViews rv = new RemoteViews(ctx.getPackageName(), R.layout.widget_row);
            rv.setTextViewText(R.id.mark, r.mark);
            CharSequence t = r.text;
            if (r.done && "undo".equals(r.act)) {
                SpannableString sp = new SpannableString(r.text);
                sp.setSpan(new StrikethroughSpan(), 0, sp.length(), 0);
                t = sp;
            }
            rv.setTextViewText(R.id.text, t);
            rv.setTextViewText(R.id.side, r.side);
            int text = ctx.getColor(R.color.w_text), muted = ctx.getColor(R.color.w_muted), acc = ctx.getColor(R.color.w_acc), late = ctx.getColor(R.color.w_late);
            rv.setTextColor(R.id.text, r.header ? acc : r.muted ? muted : r.late ? late : text);
            rv.setTextColor(R.id.side, r.late ? late : muted);
            rv.setTextColor(R.id.mark, r.muted ? muted : r.late ? late : acc);
            if (r.header) {
                rv.setTextViewTextSize(R.id.text, android.util.TypedValue.COMPLEX_UNIT_SP, 12);
            }
            Intent fi = new Intent();
            fi.putExtra("act", r.header ? "open" : r.act);
            fi.putExtra("id", r.id);
            fi.putExtra("slot", r.slot);
            fi.putExtra("date", r.date);
            fi.putExtra("extra", r.extra);
            rv.setOnClickFillInIntent(R.id.row, fi);
            return rv;
        }

        @Override
        public RemoteViews getLoadingView() {
            return null;
        }

        @Override
        public int getViewTypeCount() {
            return 1;
        }

        @Override
        public long getItemId(int i) {
            return i;
        }

        @Override
        public boolean hasStableIds() {
            return false;
        }
    }
}
