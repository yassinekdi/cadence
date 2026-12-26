#!/usr/bin/env python3
"""Dismisses the welcome screens, without an account, so the real screens can be captured.
Needed once after a setup or a reset:  scripts/probe/first_run.py emulator-5580 [app...]"""
import os, re, subprocess, sys, time
import xml.etree.ElementTree as ET

ADB = [os.path.join(os.environ.get("ANDROID_HOME", os.path.expanduser("~/android-sdk")),
                    "platform-tools/adb"), "-s", sys.argv[1]]
# Never "Sign in" or "Allow". First match wins.
LABELS = ["use without an account", "use messages without an account", "skip", "no thanks", "not now",
          "don’t allow", "don't allow", "reject all", "got it", "no, thanks", "dismiss",
          "ask me in a week", "next"]
APPS = {
    "contacts": "-a android.intent.action.VIEW -d content://com.android.contacts/contacts",
    "messages": "-a android.intent.action.MAIN -c android.intent.category.APP_MESSAGING",
    "maps": "-a android.intent.action.VIEW -d geo:48.8566,2.3522 com.google.android.apps.maps",
    "chrome": "-a android.intent.action.VIEW -d https://en.wikipedia.org/wiki/Coffee com.android.chrome",
    "youtube": "-n com.google.android.youtube/.HomeActivity",
    "camera": "-a android.media.action.STILL_IMAGE_CAMERA",
}

def shell(command):
    return subprocess.run(ADB + ["shell", command], capture_output=True, text=True).stdout

def find():
    xml = shell("uiautomator dump /sdcard/ui.xml >/dev/null 2>&1; cat /sdcard/ui.xml; rm -f /sdcard/ui.xml")
    try:
        nodes = list(ET.fromstring(xml).iter("node"))
    except ET.ParseError:
        return None
    for label in LABELS:
        for n in nodes:
            if label in (n.get("text").lower(), n.get("content-desc").lower()):
                x1, y1, x2, y2 = map(int, re.findall(r"\d+", n.get("bounds")))
                return label, (x1 + x2) // 2, (y1 + y2) // 2

for app, intent in APPS.items():
    if sys.argv[2:] and app not in sys.argv[2:]:
        continue
    shell("am start -W -f 0x10008000 " + intent)
    time.sleep(3)
    misses, last = 0, None
    for _ in range(8):
        hit = find()
        if hit and hit == last:
            # The button did not react: it is listed but below the visible part, so scroll to it
            shell("input swipe 300 1000 300 200 200")
            last = None
        elif hit:
            last = hit
            print(f"{app}: {hit[0]}", flush=True)
            shell(f"input tap {hit[1]} {hit[2]}")
            misses = 0
        else:
            misses += 1
            if misses == 2:
                break
        time.sleep(2)
