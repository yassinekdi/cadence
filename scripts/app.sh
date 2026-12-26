#!/usr/bin/env bash
# Installs Cadence, or plays it a recording instead of the microphone.
#   scripts/app.sh emulator-5580 install          builds, installs, and allows what it needs
#   scripts/app.sh emulator-5580 play file.wav    16 kHz, mono. Prints what was heard and done, with times
#   scripts/app.sh emulator-5580 collect          moves what the app saved to this computer, if its switch is on (D74): never in git
set -euo pipefail
export ANDROID_HOME="${ANDROID_HOME:-$HOME/android-sdk}"
APP="$(cd "$(dirname "$0")/../app" && pwd)"
adb() { "$ANDROID_HOME/platform-tools/adb" -s "$SERIAL" "$@"; }
SERIAL="${1:?Which device?}"
FILES=/sdcard/Android/data/cadence.phone/files
COLLECTED="${COLLECTED:-$HOME/cadence-models/collected}"
SERVICE=cadence.phone/cadence.phone.CadenceService

wait_for() {   # command, seconds: stops at once if the app crashed
  for _ in $(seq $(($2 * 3))); do
    adb shell "$1" >/dev/null 2>&1 && return
    if adb logcat -d -b crash | grep -q cadence.phone; then adb logcat -d -b crash | tail -25; exit 1; fi
    sleep 0.3
  done
  echo "Still waiting after $2 s: $1"; exit 1
}

case "${2:-}" in
  install)
    "$APP/gradlew" -q -p "$APP" :phone:assembleDebug
    adb logcat -b crash -c
    adb install -r "$APP/phone/build/outputs/apk/debug/phone-debug.apk" | tail -1
    adb shell pm grant cadence.phone android.permission.RECORD_AUDIO
    # Keeps the other accessibility services. Android forgets ours if it is written before the app is registered
    for _ in $(seq 20); do
      others="$(adb shell settings get secure enabled_accessibility_services | tr -d '\r' | tr ':' '\n' | grep -vE '^null$|^cadence.phone/' | paste -sd:)" || true
      adb shell settings put secure enabled_accessibility_services "${others:+$others:}$SERVICE"
      adb shell settings put secure accessibility_enabled 1
      sleep 0.5
      adb shell dumpsys accessibility | grep 'Bound services' | grep -q Cadence && break
    done
    wait_for "[ -d $FILES ]" 10
    echo "Ready" ;;
  play)
    adb push "${3:?Which recording?}" "$FILES/play.wav" >/dev/null
    before="$(adb shell "ls $FILES/test 2>/dev/null" | tr -d '\r' | grep 'jsonl$' | tail -1)" || true
    adb logcat -b crash -c
    adb shell am broadcast -a cadence.PLAY --es file play.wav >/dev/null
    wait_for "ls $FILES/test | grep 'jsonl\$' | tail -1 | grep -vx '${before:-none}'" "$(($(stat -c %s "$3") / 32000 + 15))"
    adb shell "cat $FILES/test/\$(ls $FILES/test | grep 'jsonl\$' | tail -1)" ;;
  collect)
    mkdir -p "$COLLECTED"
    same() { [ "$(adb shell sha256sum "$FILES/collected/$1" | cut -d' ' -f1)" = "$(sha256sum "$COLLECTED/$1" 2>/dev/null | cut -d' ' -f1)" ]; }
    # Only complete sessions: their names are numbers, so nothing else can be deleted
    for name in $(adb shell "ls $FILES/collected 2>/dev/null" | tr -d '\r' | sed -nE 's/^([0-9]+)\.jsonl$/\1/p'); do
      for file in "$name.wav" "$name.jsonl"; do
        [ -e "$COLLECTED/$file" ] || adb pull "$FILES/collected/$file" "$COLLECTED/" >/dev/null
      done
      if same "$name.wav" && same "$name.jsonl"; then
        adb shell rm "$FILES/collected/$name.wav" "$FILES/collected/$name.jsonl"
        echo "Copied, then deleted from the phone: $FILES/collected/$name.wav and .jsonl"
      else
        echo "Not identical, kept on the phone: $FILES/collected/$name"
      fi
    done
    echo "$(find "$COLLECTED" -name '*.jsonl' | wc -l) sessions in $COLLECTED" ;;
  *) grep '^#  ' "$0"; exit 1 ;;
esac
