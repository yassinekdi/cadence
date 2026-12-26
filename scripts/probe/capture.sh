#!/usr/bin/env bash
# Opens each screen of the inspection, reads it with the probe and takes a screenshot.
#   scripts/probe/capture.sh emulator-5580 output_folder [screen...]
set -euo pipefail
ADB=("${ANDROID_HOME:-$HOME/android-sdk}/platform-tools/adb" -s "$1")
OUT="$2"; shift 2
ONLY=" $* "
FILES=/sdcard/Android/data/vta.probe/files
mkdir -p "$OUT"

# name, seconds to wait, then the command that opens the screen
screen() {
  local name="$1" wait="$2"; shift 2
  if [ "$ONLY" != "  " ] && [[ "$ONLY" != *" $name "* ]]; then return; fi
  "${ADB[@]}" shell "$*" >/dev/null 2>&1 < /dev/null || echo "$name: could not open"
  sleep "$wait"
  "${ADB[@]}" shell rm -f "$FILES/$name.json"
  "${ADB[@]}" shell am broadcast -a vta.probe.CAPTURE --es name "$name" >/dev/null
  "${ADB[@]}" exec-out screencap -p > "$OUT/$name.png"
  local i
  for i in $(seq 1 20); do
    # The file is complete once its last character is the closing brace
    if [ "$("${ADB[@]}" shell "tail -c 1 $FILES/$name.json 2>/dev/null")" = "}" ]; then
      "${ADB[@]}" pull -q "$FILES/$name.json" "$OUT/" >/dev/null
      echo "$name"
      return
    fi
    sleep 0.5
  done
  echo "$name: NO CAPTURE"
}

GO="am start -W -f 0x10008000"   # new task, cleared: always the same starting point
screen home 2 "input keyevent HOME"
screen settings 2 "$GO -a android.settings.SETTINGS"
screen settings_display 2 "$GO -a android.settings.DISPLAY_SETTINGS"
screen phone 3 "$GO -n com.google.android.dialer/.extensions.GoogleDialtactsActivity"
screen phone_dial 3 "$GO -a android.intent.action.DIAL -d tel:0100000001"
screen contacts 3 "$GO -a android.intent.action.VIEW -d content://com.android.contacts/contacts"
screen messages 3 "$GO -a android.intent.action.MAIN -c android.intent.category.APP_MESSAGING"
screen messages_write 3 "$GO -a android.intent.action.SENDTO -d smsto:0100000001 --es sms_body hello"
screen clock_timer 2 "$GO -a android.intent.action.SHOW_TIMERS"
screen maps 6 "$GO -a android.intent.action.VIEW -d geo:48.8566,2.3522 com.google.android.apps.maps"
screen maps_search 6 "$GO -a android.intent.action.VIEW -d 'geo:48.8566,2.3522?q=coffee' com.google.android.apps.maps"
screen chrome_page 6 "$GO -a android.intent.action.VIEW -d https://en.wikipedia.org/wiki/Coffee com.android.chrome"
# YouTube needs a recent version, so a phone with a (test) Google account
screen youtube_video 9 "$GO -a android.intent.action.VIEW -d https://www.youtube.com/watch?v=aqz-KE-bpKQ com.google.android.youtube"
screen youtube_controls 1 "input tap 540 450"   # right after youtube_video: shows the player buttons
screen camera 4 "$GO -a android.media.action.STILL_IMAGE_CAMERA"
