package se.navet.familjetavlan;

import android.app.Activity;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.os.Build;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.KeyEvent;
import android.view.View;
import android.view.WindowManager;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import java.net.HttpURLConnection;
import java.net.URL;

/**
 * Familjetavlan – en tunn WebView-app som visar tavlan från Home Assistant-tillägget.
 * Fungerar på telefon, surfplatta och Google TV / Android TV.
 */
public class MainActivity extends Activity {

    static final String PREFS = "ft";
    static final int REQ_FILE = 42;

    private WebView web;
    private SharedPreferences sp;
    private ValueCallback<Uri[]> chooser;
    private boolean failed = false;
    private final Handler ui = new Handler(Looper.getMainLooper());

    private final Runnable retry = new Runnable() {
        @Override
        public void run() {
            if (failed) {
                connect();
            }
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        sp = getSharedPreferences(PREFS, MODE_PRIVATE);
        if (!sp.getString("pushPerson", "").isEmpty()) {
            PushService.start(this);
        }

        UpdateCheck.autoCheck(this);
        web = new WebView(this);
        web.setBackgroundColor(Color.parseColor("#f5f1ea"));
        setContentView(web);
        web.setFocusable(true);
        web.setFocusableInTouchMode(true);
        web.requestFocus();

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);
        s.setAllowFileAccess(false);
        s.setLoadWithOverviewMode(true);
        s.setCacheMode(WebSettings.LOAD_DEFAULT);

        CookieManager cm = CookieManager.getInstance();
        cm.setAcceptCookie(true);
        cm.setAcceptThirdPartyCookies(web, true);

        web.addJavascriptInterface(new Bridge(), "FTApp");

        web.setWebViewClient(new WebViewClient() {
            @Override
            public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) {
                if (r.isForMainFrame()) {
                    failed = true;
                    showError();
                }
            }

            @Override
            public void onPageFinished(WebView v, String url) {
                if (url != null && !url.startsWith("data:") && !"about:blank".equals(url)) {
                    failed = false;
                    CookieManager.getInstance().flush();
                }
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                Uri u = r.getUrl();
                String sch = u.getScheme();
                if ("tel".equals(sch) || "mailto".equals(sch) || "geo".equals(sch) || "sms".equals(sch)) {
                    try {
                        startActivity(new Intent(Intent.ACTION_VIEW, u));
                    } catch (Exception ignored) {
                    }
                    return true;
                }
                return false;
            }
        });

        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView w, ValueCallback<Uri[]> cb, FileChooserParams p) {
                if (chooser != null) {
                    chooser.onReceiveValue(null);
                }
                chooser = cb;
                try {
                    startActivityForResult(p.createIntent(), REQ_FILE);
                } catch (Exception e) {
                    chooser = null;
                    return false;
                }
                return true;
            }
        });

        if (sp.getString("url", "").trim().isEmpty()) {
            startActivity(new Intent(this, SettingsActivity.class));
        } else {
            connect();
        }
    }

    /** Välj första adress som svarar (lokal först, sedan extern) och ladda tavlan. */
    private void connect() {
        final String a = normalize(sp.getString("url", ""));
        final String b = normalize(sp.getString("url2", ""));
        final String pin = sp.getString("pin", "").trim();
        if (a.isEmpty() && b.isEmpty()) {
            startActivity(new Intent(this, SettingsActivity.class));
            return;
        }
        new Thread(new Runnable() {
            @Override
            public void run() {
                String chosen = null;
                if (!a.isEmpty() && reachable(a)) {
                    chosen = a;
                } else if (!b.isEmpty() && reachable(b)) {
                    chosen = b;
                }
                if (chosen == null) {
                    chosen = a.isEmpty() ? b : a;
                }
                final String base = chosen;
                ui.post(new Runnable() {
                    @Override
                    public void run() {
                        String u = base;
                        if (!pin.isEmpty()) {
                            u = base + "?pin=" + Uri.encode(pin);
                        }
                        web.loadUrl(u);
                        ui.removeCallbacks(retry);
                        ui.postDelayed(retry, 20000);
                    }
                });
            }
        }).start();
    }

    static String normalize(String u) {
        u = u == null ? "" : u.trim();
        if (u.isEmpty()) {
            return "";
        }
        if (!u.startsWith("http://") && !u.startsWith("https://")) {
            u = "http://" + u;
        }
        if (!u.endsWith("/")) {
            u = u + "/";
        }
        return u;
    }

    static boolean reachable(String base) {
        HttpURLConnection c = null;
        try {
            c = (HttpURLConnection) new URL(base + "api/health").openConnection();
            c.setConnectTimeout(2500);
            c.setReadTimeout(3000);
            int code = c.getResponseCode();
            return code > 0 && code < 500;
        } catch (Exception e) {
            return false;
        } finally {
            if (c != null) {
                c.disconnect();
            }
        }
    }

    private void showError() {
        String html = "<html><head><meta name='viewport' content='width=device-width,initial-scale=1'></head>"
                + "<body style='font-family:sans-serif;background:#f5f1ea;color:#27221d;text-align:center;padding:12vh 24px'>"
                + "<div style='font-size:64px'>🏠</div><h2>Hittar inte tavlan</h2>"
                + "<p style='color:#8b8279'>Kontrollera att du är på hemmanätverket och att tillägget Familjetavlan körs i Home Assistant.<br>Försöker igen automatiskt…</p>"
                + "<p><button style='font-size:18px;padding:12px 24px;border:0;border-radius:14px;background:#ff7a45;color:#fff' onclick='FTApp.retry()'>Försök igen</button> "
                + "<button style='font-size:18px;padding:12px 24px;border:0;border-radius:14px;background:#e6dfd5' onclick='FTApp.openSettings()'>Inställningar</button></p>"
                + "</body></html>";
        web.loadDataWithBaseURL(null, html, "text/html", "utf-8", null);
        ui.removeCallbacks(retry);
        ui.postDelayed(retry, 15000);
    }

    private void applyFlags() {
        if (sp.getBoolean("keep", true)) {
            getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        } else {
            getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        }
        View d = getWindow().getDecorView();
        if (sp.getBoolean("full", false)) {
            d.setSystemUiVisibility(View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                    | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                    | View.SYSTEM_UI_FLAG_FULLSCREEN
                    | View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                    | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
                    | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN);
        } else {
            d.setSystemUiVisibility(View.SYSTEM_UI_FLAG_VISIBLE);
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        applyFlags();
        web.onResume();
        if (sp.getBoolean("dirty", false)) {
            sp.edit().putBoolean("dirty", false).apply();
            connect();
        } else if (failed) {
            connect();
        }
    }

    @Override
    protected void onPause() {
        super.onPause();
        web.onPause();
        CookieManager.getInstance().flush();
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (hasFocus) {
            applyFlags();
        }
    }

    @Override
    protected void onDestroy() {
        ui.removeCallbacksAndMessages(null);
        super.onDestroy();
    }

    @Override
    protected void onActivityResult(int req, int res, Intent data) {
        if (req == REQ_FILE && chooser != null) {
            chooser.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(res, data));
            chooser = null;
        } else {
            super.onActivityResult(req, res, data);
        }
    }

    private boolean isTelevision() {
        try {
            android.app.UiModeManager um = (android.app.UiModeManager) getSystemService(UI_MODE_SERVICE);
            if (um != null && um.getCurrentModeType() == android.content.res.Configuration.UI_MODE_TYPE_TELEVISION) return true;
        } catch (Exception ignored) {
        }
        return !getPackageManager().hasSystemFeature("android.hardware.touchscreen")
                || getPackageManager().hasSystemFeature("android.software.leanback");
    }

    @Override
    public boolean onKeyDown(int keyCode, KeyEvent event) {
        if (keyCode == KeyEvent.KEYCODE_MENU) {
            startActivity(new Intent(this, SettingsActivity.class));
            return true;
        }
        return super.onKeyDown(keyCode, event);
    }

    @Override
    public void onBackPressed() {
        web.evaluateJavascript(
                "(function(){if(window.ftBack&&window.ftBack())return 1;var m=document.querySelector('#modal .ov');if(m){closeModal();return 1}return 0})()",
                new ValueCallback<String>() {
                    @Override
                    public void onReceiveValue(String v) {
                        if (!"1".equals(v)) {
                            finish();
                        }
                    }
                });
    }

    /** Anropas från webbsidan som window.FTApp.* */
    private class Bridge {
        @JavascriptInterface
        public String getPush() {
            return sp.getString("pushPerson", "");
        }

        @JavascriptInterface
        public void setPush(final String person) {
            ui.post(new Runnable() {
                @Override
                public void run() {
                    String p = person == null ? "" : person.trim();
                    sp.edit().putString("pushPerson", p).putLong("pushLast", 0).apply();
                    if (p.isEmpty()) {
                        PushService.stop(MainActivity.this);
                        return;
                    }
                    if (Build.VERSION.SDK_INT >= 33
                            && checkSelfPermission("android.permission.POST_NOTIFICATIONS") != PackageManager.PERMISSION_GRANTED) {
                        requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"}, 77);
                    }
                    PushService.createChannels(MainActivity.this);
                    PushService.start(MainActivity.this);
                }
            });
        }

        @JavascriptInterface
        public void allowBackground() {
            ui.post(new Runnable() {
                @Override
                public void run() {
                    try {
                        Intent i = new Intent(android.provider.Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS,
                                Uri.parse("package:" + getPackageName()));
                        startActivity(i);
                    } catch (Exception e) {
                        try {
                            startActivity(new Intent(android.provider.Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS));
                        } catch (Exception ignored) {
                        }
                    }
                }
            });
        }

        @JavascriptInterface
        public void setImmersive(final boolean on) {
            ui.post(new Runnable() {
                @Override
                public void run() {
                    if (on) {
                        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                                | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                                | View.SYSTEM_UI_FLAG_FULLSCREEN
                                | View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                                | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
                                | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN);
                    } else {
                        applyFlags();
                    }
                }
            });
        }

        @JavascriptInterface
        public boolean isTv() {
            return isTelevision();
        }

        @JavascriptInterface
        public void openSettings() {
            ui.post(new Runnable() {
                @Override
                public void run() {
                    startActivity(new Intent(MainActivity.this, SettingsActivity.class));
                }
            });
        }

        @JavascriptInterface
        public void openUrl(final String url) {
            if (url == null || !(url.startsWith("http://") || url.startsWith("https://"))) return;
            ui.post(new Runnable() {
                @Override
                public void run() {
                    try {
                        startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)));
                    } catch (Exception ignored) {
                    }
                }
            });
        }

        @JavascriptInterface
        public void retry() {
            ui.post(new Runnable() {
                @Override
                public void run() {
                    connect();
                }
            });
        }
    }
}
