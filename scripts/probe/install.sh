#!/usr/bin/env bash
# Builds the probe outside the repo, then installs and turns it on.
#   scripts/probe/install.sh emulator-5580
set -euo pipefail
SDK="${ANDROID_HOME:-$HOME/android-sdk}"
BT="$SDK/build-tools/35.0.0"
JAR="$SDK/platforms/android-34/android.jar"
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="$(mktemp -d)"
KEY="$HOME/.android/debug.keystore"
trap 'rm -rf "$OUT"' EXIT

[ -f "$KEY" ] || keytool -genkeypair -keystore "$KEY" -alias androiddebugkey -storepass android \
  -keypass android -keyalg RSA -validity 10000 -dname "CN=Android Debug,O=Android,C=US"
"$BT/aapt2" compile --dir "$HERE/res" -o "$OUT/res.zip"
"$BT/aapt2" link -I "$JAR" --manifest "$HERE/AndroidManifest.xml" -o "$OUT/raw.apk" "$OUT/res.zip"
javac -nowarn --release 11 -cp "$JAR" -d "$OUT/classes" "$HERE/Probe.java"
"$BT/d8" --min-api 33 --lib "$JAR" --output "$OUT" $(find "$OUT/classes" -name '*.class')
(cd "$OUT" && zip -q raw.apk classes.dex)
"$BT/zipalign" -f 4 "$OUT/raw.apk" "$OUT/probe.apk"
"$BT/apksigner" sign --ks "$KEY" --ks-pass pass:android "$OUT/probe.apk"
ADB=("$SDK/platform-tools/adb" -s "$1")
"${ADB[@]}" install -r "$OUT/probe.apk"
"${ADB[@]}" shell settings put secure enabled_accessibility_services vta.probe/.Probe
"${ADB[@]}" shell settings put secure accessibility_enabled 1
