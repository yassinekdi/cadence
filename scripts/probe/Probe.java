package vta.probe;

import android.accessibilityservice.AccessibilityService;
import android.content.*;
import android.graphics.Rect;
import android.util.Log;
import android.view.accessibility.*;
import java.io.*;
import org.json.*;

/** Throwaway tool for the screen inspection (step 1). On a broadcast, reads the current screen,
 *  times it, and writes the tree to a file. Only adb can send the broadcast (DUMP permission). */
public class Probe extends AccessibilityService {
    static final int RUNS = 10;
    int count;

    @Override protected void onServiceConnected() {
        registerReceiver(new BroadcastReceiver() {
            @Override public void onReceive(Context c, Intent i) {
                String name = i.getStringExtra("name");
                // "all" also reads the views that apps mark as not important for accessibility
                android.accessibilityservice.AccessibilityServiceInfo info = getServiceInfo();
                int all = android.accessibilityservice.AccessibilityServiceInfo.FLAG_INCLUDE_NOT_IMPORTANT_VIEWS;
                info.flags = i.getBooleanExtra("all", false) ? info.flags | all : info.flags & ~all;
                setServiceInfo(info);
                try { capture(name); Log.i("VTAPROBE", "done " + name); }
                catch (Exception e) { Log.e("VTAPROBE", "failed " + name + " " + e); }
            }
        }, new IntentFilter("vta.probe.CAPTURE"), "android.permission.DUMP", null, RECEIVER_EXPORTED);
        Log.i("VTAPROBE", "ready");
    }

    void capture(String name) throws Exception {
        JSONObject out = new JSONObject();
        // The app windows, then the timings. "cold" empties Android's cache first; "warm" does not.
        out.put("cold_ms", time(true, 0));
        out.put("cold_prefetch_ms", time(true, AccessibilityNodeInfo.FLAG_PREFETCH_DESCENDANTS_HYBRID));
        out.put("warm_ms", time(false, 0));
        AccessibilityNodeInfo root = getRootInActiveWindow();
        if (root == null) throw new IOException("no active window");
        out.put("package", root.getPackageName());
        count = 0;
        out.put("tree", read(root));
        out.put("nodes", count);
        JSONArray windows = new JSONArray();
        for (AccessibilityWindowInfo w : getWindows())
            windows.put(new JSONObject().put("type", w.getType()).put("title", String.valueOf(w.getTitle())));
        out.put("windows", windows);
        try (FileWriter f = new FileWriter(new File(getExternalFilesDir(null), name + ".json"))) {
            f.write(out.toString());
        }
    }

    JSONArray time(boolean cold, int prefetch) throws JSONException {
        JSONArray times = new JSONArray();
        for (int i = 0; i < RUNS; i++) {
            if (cold) clearCache();
            long start = System.nanoTime();
            AccessibilityNodeInfo root = prefetch == 0 ? getRootInActiveWindow() : getRootInActiveWindow(prefetch);
            if (root != null) read(root);
            times.put(Math.round((System.nanoTime() - start) / 1e4) / 100.0);
        }
        return times;
    }

    JSONObject read(AccessibilityNodeInfo n) throws JSONException {
        count++;
        JSONObject o = new JSONObject();
        Rect r = new Rect();
        n.getBoundsInScreen(r);
        o.put("class", n.getClassName());
        o.put("bounds", new JSONArray(new int[]{r.left, r.top, r.right, r.bottom}));
        put(o, "text", n.getText());
        put(o, "desc", n.getContentDescription());
        put(o, "hint", n.getHintText());
        put(o, "id", n.getViewIdResourceName());
        if (n.isClickable()) o.put("clickable", true);
        if (n.isEditable()) o.put("editable", true);
        if (n.isScrollable()) o.put("scrollable", true);
        if (n.isCheckable()) o.put("checked", n.isChecked());
        if (n.isPassword()) o.put("password", true);
        if (!n.isVisibleToUser()) o.put("hidden", true);
        JSONArray children = new JSONArray();
        for (int i = 0; i < n.getChildCount(); i++) {
            AccessibilityNodeInfo c = n.getChild(i);
            if (c != null) children.put(read(c));
        }
        if (children.length() > 0) o.put("children", children);
        return o;
    }

    static void put(JSONObject o, String key, CharSequence value) throws JSONException {
        if (value != null && value.length() > 0) o.put(key, value.toString());
    }

    @Override public void onAccessibilityEvent(AccessibilityEvent e) {}
    @Override public void onInterrupt() {}
}
