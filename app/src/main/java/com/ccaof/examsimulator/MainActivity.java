package com.ccaof.examsimulator;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.pm.ApplicationInfo;
import android.graphics.Insets;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.webkit.JsResult;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;

import androidx.webkit.WebViewAssetLoader;

import java.io.ByteArrayInputStream;
import java.util.Collections;

/**
 * Lightweight WebView wrapper for the existing CCAO-F Practice Exam Simulator.
 *
 * The unchanged web app (index.html + questions.js) is bundled in assets/www and served by
 * WebViewAssetLoader from the virtual origin https://appassets.androidplatform.net.
 * Nothing is loaded from the internet, so the app needs no permissions.
 */
public class MainActivity extends Activity {

    private static final String HOST = WebViewAssetLoader.DEFAULT_DOMAIN; // appassets.androidplatform.net
    private static final String START_URL = "https://" + HOST + "/assets/www/index.html";
    private static final int HEADER_COLOR = 0xFF14213D;
    private static final int PAGE_COLOR = 0xFFF3F5F8;

    private FrameLayout root;
    private WebView webView;
    private WebViewAssetLoader assetLoader;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        root = new FrameLayout(this);
        root.setBackgroundColor(HEADER_COLOR); // colour behind the status / navigation bars
        setContentView(root);
        applyWindowInsets();

        assetLoader = new WebViewAssetLoader.Builder()
                .setDomain(HOST)
                .addPathHandler("/assets/", new WebViewAssetLoader.AssetsPathHandler(this))
                .build();

        createWebView();
    }

    /** Keeps content clear of the status bar, navigation bar, display cutout and on-screen keyboard. */
    private void applyWindowInsets() {
        if (Build.VERSION.SDK_INT >= 30) {
            // Draw edge-to-edge (Android 15 enforces this) and pad the content ourselves.
            getWindow().setDecorFitsSystemWindows(false);
            root.setOnApplyWindowInsetsListener((v, insets) -> {
                Insets bars = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
                Insets ime = insets.getInsets(WindowInsets.Type.ime());
                v.setPadding(bars.left, bars.top, bars.right, Math.max(bars.bottom, ime.bottom));
                return WindowInsets.CONSUMED;
            });
        }
        // Android 7 to 10: the system positions the content and adjustResize handles the keyboard.
    }

    @SuppressLint("SetJavaScriptEnabled")
    private void createWebView() {
        webView = new WebView(this);
        webView.setBackgroundColor(PAGE_COLOR);
        webView.setOverScrollMode(WebView.OVER_SCROLL_NEVER);
        root.addView(webView, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        WebSettings s = webView.getSettings();
        s.setJavaScriptEnabled(true);      // the simulator is a JavaScript app
        s.setDomStorageEnabled(true);      // localStorage: answers, timer, flags, results
        s.setDatabaseEnabled(true);
        s.setAllowFileAccess(false);       // files are served via WebViewAssetLoader, not file://
        s.setAllowContentAccess(false);
        s.setSupportMultipleWindows(false);
        s.setBuiltInZoomControls(false);
        s.setSupportZoom(false);
        s.setMediaPlaybackRequiresUserGesture(true);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setCacheMode(WebSettings.LOAD_NO_CACHE); // always use the bundled files

        // chrome://inspect debugging for debug builds only
        WebView.setWebContentsDebuggingEnabled((getApplicationInfo().flags & ApplicationInfo.FLAG_DEBUGGABLE) != 0);

        // Backup copy of saved progress in app-private storage (see NativeStore).
        webView.addJavascriptInterface(new NativeStore(this), "CCAOFNative");

        webView.setWebViewClient(new WebViewClient() {
            @Override
            public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
                Uri url = request.getUrl();
                WebResourceResponse local = assetLoader.shouldInterceptRequest(url);
                if (local != null) return local;
                // Anything that is not a bundled file is refused: the app never uses the network.
                return new WebResourceResponse("text/plain", "utf-8", 404, "Not Found",
                        Collections.<String, String>emptyMap(), new ByteArrayInputStream(new byte[0]));
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                // Stay inside the app; never navigate to external sites.
                return !HOST.equals(request.getUrl().getHost());
            }

            @Override
            public boolean onRenderProcessGone(WebView view, RenderProcessGoneDetail detail) {
                // If the WebView renderer crashes or is killed, rebuild it. Progress is in storage.
                root.removeView(view);
                view.destroy();
                if (view == webView) {
                    webView = null;
                    createWebView();
                }
                return true;
            }
        });

        webView.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onJsBeforeUnload(WebView view, String url, String message, JsResult result) {
                result.confirm(); // progress is already saved; never show a "leave page?" dialog
                return true;
            }
        });

        webView.loadUrl(START_URL);
    }

    /** Android Back button: let the web app go back a screen; on the Home screen, leave the app. */
    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        if (webView == null) {
            super.onBackPressed();
            return;
        }
        webView.evaluateJavascript("(window.ccaofBack ? window.ccaofBack() : false)", value -> {
            if (!"true".equals(value)) {
                leaveApp();
            }
        });
    }

    @SuppressWarnings("deprecation")
    private void leaveApp() {
        super.onBackPressed();
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (webView != null) {
            webView.onResume();
            // Recalculate the exam timer from its saved start timestamp.
            webView.evaluateJavascript("window.ccaofResume && window.ccaofResume();", null);
        }
    }

    @Override
    protected void onPause() {
        if (webView != null) {
            // Ask the page to save immediately before the app goes to the background.
            webView.evaluateJavascript("window.dispatchEvent(new Event('pagehide'));", null);
            webView.onPause();
        }
        super.onPause();
    }

    @Override
    protected void onDestroy() {
        if (webView != null) {
            root.removeView(webView);
            webView.destroy();
            webView = null;
        }
        super.onDestroy();
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (Build.VERSION.SDK_INT >= 30 && hasFocus) {
            root.requestApplyInsets();
        }
    }
}
