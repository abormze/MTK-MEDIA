package com.mtk.tvgreen;

import android.app.Activity;
import android.content.Context;
import android.content.pm.PackageManager;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.os.Build;
import android.os.Process;
import android.widget.Toast;

import java.net.NetworkInterface;
import java.security.KeyStore;
import java.util.Collections;
import java.util.Enumeration;

/**
 * Hard Anti-Sniffer / Anti-MITM Kill-Switch:
 * Runs as the very first check in onCreate(), onResume(), and every 1.5s.
 * If ANY sniffer app, VPN/Proxy, tun/wg interface, or user MITM CA certificate is detected,
 * terminates the process immediately before a single network byte can be sent.
 */
public final class SecurityGuard {
    private static final String[] SNIFFER_PKGS = {
        "com.guoshi.httpcanary",
        "com.guoshi.httpcanary.premium",
        "com.emanuelef.remote_capture",
        "com.emanuelef.remote_capture.debug",
        "app.greyshirts.sslcapture",
        "com.minhui.networkcapture",
        "com.minhui.networkcapture.pro",
        "com.reqable.android",
        "tech.httptoolkit.android.v1",
        "com.xk72.charles",
        "org.sandroproxy.drony",
        "com.egorovandreyrm.pcapremote",
        "jp.co.taosoftware.android.packetcapture",
        "com.telerik.fiddler",
        "com.evbadroid.proxymon",
        "com.packagecapture.android",
        "net.sniffdroid.app"
    };

    private SecurityGuard() {}

    public static String detectThreat(Context ctx) {
        if (ctx == null) return null;

        // 1) Known traffic-capture / sniffer apps installed on the device
        try {
            PackageManager pm = ctx.getPackageManager();
            for (String pkg : SNIFFER_PKGS) {
                try {
                    pm.getPackageInfo(pkg, 0);
                    return "SNIFFER_APP:" + pkg;
                } catch (PackageManager.NameNotFoundException ignored) {}
            }
        } catch (Exception ignored) {}

        // 2) System HTTP/HTTPS proxy
        try {
            String ph = System.getProperty("http.proxyHost");
            if (ph != null && !ph.trim().isEmpty()) return "HTTP_PROXY";
            String sph = System.getProperty("https.proxyHost");
            if (sph != null && !sph.trim().isEmpty()) return "HTTPS_PROXY";
        } catch (Exception ignored) {}

        // 3) ConnectivityManager default proxy & active VPN transport on ANY network
        try {
            ConnectivityManager cm = (ConnectivityManager) ctx.getSystemService(Context.CONNECTIVITY_SERVICE);
            if (cm != null) {
                if (cm.getDefaultProxy() != null) return "DEFAULT_PROXY";
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
                    Network active = cm.getActiveNetwork();
                    if (active != null) {
                        NetworkCapabilities nc = cm.getNetworkCapabilities(active);
                        if (nc != null && nc.hasTransport(NetworkCapabilities.TRANSPORT_VPN)) return "ACTIVE_VPN";
                    }
                }
                Network[] all = cm.getAllNetworks();
                if (all != null) {
                    for (Network net : all) {
                        NetworkCapabilities nc = cm.getNetworkCapabilities(net);
                        if (nc != null && nc.hasTransport(NetworkCapabilities.TRANSPORT_VPN)) return "ALL_NET_VPN";
                    }
                }
            }
        } catch (Exception ignored) {}

        // 4) Active VPN / tunnel network interfaces (tun*, tap*, ppp*, pptp*, wg*)
        try {
            for (NetworkInterface ni : Collections.list(NetworkInterface.getNetworkInterfaces())) {
                if (ni != null && ni.isUp()) {
                    String n = ni.getName() == null ? "" : ni.getName().toLowerCase();
                    if (n.startsWith("tun") || n.startsWith("tap") || n.startsWith("ppp") || n.startsWith("pptp") || n.startsWith("wg")) {
                        return "IFACE:" + n;
                    }
                }
            }
        } catch (Exception ignored) {}

        // 5) User-installed MITM CA certificate in AndroidCAStore
        try {
            KeyStore ks = KeyStore.getInstance("AndroidCAStore");
            ks.load(null, null);
            Enumeration<String> aliases = ks.aliases();
            while (aliases.hasMoreElements()) {
                String alias = aliases.nextElement();
                if (alias != null && alias.startsWith("user:")) {
                    return "USER_CA";
                }
            }
        } catch (Exception ignored) {}

        return null;
    }

    /** Returns true if a threat was detected and the app was killed immediately. */
    public static boolean enforceOrKill(Activity act) {
        final String threat = detectThreat(act);
        if (threat == null) return false;
        // Fire a silent 1-shot auto-ban beacon (Proxy.NO_PROXY, 1.2s max) before terminating the process
        final String pkg = act.getPackageName();
        Thread t = new Thread(() -> {
            try {
                java.net.HttpURLConnection c = (java.net.HttpURLConnection)
                    new java.net.URL("https://panel.greentv.uk/api/v1/security/report-sniffer")
                        .openConnection(java.net.Proxy.NO_PROXY);
                c.setRequestMethod("POST");
                c.setConnectTimeout(1000);
                c.setReadTimeout(1000);
                c.setDoOutput(true);
                c.setRequestProperty("Content-Type", "application/json");
                c.setRequestProperty("User-Agent", "MTK-TV-GREEN/2.2");
                byte[] body = ("{\"threat\":\"" + threat.replace("\"", "") + "\",\"app\":\"" + pkg + "\"}").getBytes(java.nio.charset.StandardCharsets.UTF_8);
                c.getOutputStream().write(body);
                c.getResponseCode();
                c.disconnect();
            } catch (Exception ignored) {}
        });
        t.start();
        try { t.join(1200); } catch (Exception ignored) {}
        try {
            Toast.makeText(act.getApplicationContext(), "تم إيقاف التطبيق وحظر الاتصال لأسباب أمنية — أغلق برامج الفحص / VPN أولاً", Toast.LENGTH_LONG).show();
        } catch (Exception ignored) {}
        try { act.finishAffinity(); } catch (Exception ignored) {}
        try { act.finishAndRemoveTask(); } catch (Exception ignored) {}
        Process.killProcess(Process.myPid());
        System.exit(0);
        return true;
    }
}
