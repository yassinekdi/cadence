#!/usr/bin/env bash
# Builds the speech test app outside the repo, installs it and runs one model on a few recordings, at normal speed.
#   eval/speech/android/run.sh emulator-5580 tinyasr|gigaam-160|gigaam-320 [threads]
#   eval/speech/android/run.sh <device> record    installs the app and opens the recording screen
#   eval/speech/android/run.sh <device> fetch user-quiet     copies the user's recordings to ~/cadence-models/audio-user-quiet, a new folder
# The result goes to ~/cadence-models/results/phone/<device>-<model>-<threads>.json
# Fetch the recordings first, then remove it from the phone with: adb -s <device> uninstall vta.speechtest
set -euo pipefail
SERIAL="$1"; MODEL="$2"; THREADS="${3:-2}"
SDK="${ANDROID_HOME:-$HOME/android-sdk}"
BT="$SDK/build-tools/35.0.0"; JAR="$SDK/platforms/android-34/android.jar"
CLANG="$SDK/ndk/28.2.13676358/toolchains/llvm/prebuilt/linux-x86_64/bin"
HERE="$(cd "$(dirname "$0")" && pwd)"; HOME_M="$HOME/cadence-models"; ORT="$HOME_M/android/ort"; TINY="$HOME_M/tinyasr-src"
KEY="$HOME/.android/debug.keystore"
OUT="$(mktemp -d)"; trap 'rm -rf "$OUT"' EXIT
adb() { "$SDK/platform-tools/adb" -s "$SERIAL" "$@"; }
FILES="/sdcard/Android/data/vta.speechtest/files"

if [ "$MODEL" = fetch ]; then
  TO="$HOME_M/audio-${3:?Name the recordings, for example user-quiet}"
  mkdir "$TO"   # never over earlier recordings
  adb pull "$FILES/user/." "$TO/" >/dev/null
  rm -f "$TO/"*.part
  echo "$(ls "$TO" | grep -c 'wav$') recordings in $TO"
  exit
fi

for abi in arm64-v8a:aarch64 x86_64:x86_64; do
  dir="$OUT/lib/${abi%:*}"; cpu="${abi#*:}"; mkdir -p "$dir"
  "$CLANG/$cpu-linux-android33-clang" -O2 -shared -fPIC -Wl,-z,max-page-size=16384 -I "$TINY/include" "$HERE/tiny.c" \
    "$TINY/target/$cpu-linux-android/release/libtinyasr.a" -lm -ldl -o "$dir/libtiny.so"
  cp "$ORT/jni/${abi%:*}/"*.so "$dir/"
done
mkdir "$OUT/assets"; cp "$HERE/../my_sentences.txt" "$OUT/assets/"
"$BT/aapt2" link -I "$JAR" -A "$OUT/assets" --manifest "$HERE/AndroidManifest.xml" -o "$OUT/raw.apk"
javac -nowarn --release 11 -cp "$JAR:$ORT/classes.jar" -d "$OUT/classes" "$HERE"/*.java
"$BT/d8" --min-api 33 --lib "$JAR" --output "$OUT" $(find "$OUT/classes" -name '*.class') "$ORT/classes.jar"
(cd "$OUT" && zip -qr raw.apk classes.dex lib)
"$BT/zipalign" -f -P 16 4 "$OUT/raw.apk" "$OUT/app.apk"
"$BT/apksigner" sign --ks "$KEY" --ks-pass pass:android "$OUT/app.apk"
adb install -r "$OUT/app.apk" >/dev/null
if [ "$MODEL" = record ]; then
  adb shell am start -W -n vta.speechtest/.Record >/dev/null
  exit
fi
adb shell "am force-stop vta.speechtest; rm -f $FILES/result.json; am start -W -n vta.speechtest/.Main; sleep 1; am force-stop vta.speechtest" >/dev/null

# About 15 recordings: one voice per sentence, every third sentence.
"$HOME_M/env/bin/python" - "$OUT" <<'P'
import json, sys
from pathlib import Path
clips = json.loads((Path.home() / "cadence-models/audio/clips.json").read_text())
voices = {"fr": ["siwis", "tom", "upmc"], "en": ["lessac", "ryan"]}
keep = [c for c in clips if int(c["id"][:2]) % 3 == 0 and c["id"][6:] == voices[c["lang"]][int(c["id"][:2]) // 3 % len(voices[c["lang"]])]]
Path(sys.argv[1], "clips.json").write_text(json.dumps(keep, ensure_ascii=False))
P
adb push "$OUT/clips.json" "$FILES/" >/dev/null 2>&1
adb push --sync "$HOME_M/audio/"*.wav "$FILES/audio/" >/dev/null 2>&1
if [ "$MODEL" = tinyasr ]; then
  adb push --sync "$HOME_M/tinyasr-models/models/"{fr-de.tzf,en-ru-uk.tzf,silero_vad.onnx} "$FILES/tinyasr/" >/dev/null 2>&1
else
  adb push --sync "$HOME_M/gigaam/int4/"{encoder_step.onnx,encoder_step.onnx.data,decoder_raw.onnx,joint_raw.onnx,vocab_raw.txt,config.json} "$FILES/gigaam/" >/dev/null 2>&1
fi
adb shell am start -W -n vta.speechtest/.Main --es model "$MODEL" --ei threads "$THREADS" >/dev/null
for _ in $(seq 600); do   # as long as the app is alive, 10 minutes at most
  adb shell "[ -f $FILES/result.json ]" && break
  adb shell pidof vta.speechtest >/dev/null || { echo "The app stopped"; adb logcat -d -b crash -t 30; exit 1; }
  sleep 1
done
RESULT="$HOME_M/results/phone/$SERIAL-$MODEL-$THREADS.json"
adb pull "$FILES/result.json" "$RESULT" >/dev/null
adb shell am force-stop vta.speechtest
head -c 1500 "$RESULT" | grep '^ERROR' && exit 1
echo "$RESULT"
