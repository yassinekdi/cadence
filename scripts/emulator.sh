#!/usr/bin/env bash
# Creates and controls the test emulators (D35, D37, D41).
# Android files stay outside the repo: the SDK in $ANDROID_HOME, the virtual phone in ~/.android/avd.
#
#   scripts/emulator.sh setup   install what is missing and create the virtual phone
#   scripts/emulator.sh start   start it and wait until it is ready (HEADLESS=1 for no window)
#   scripts/emulator.sh stop    shut it down
#   scripts/emulator.sh reset   start it again with everything erased
#   scripts/emulator.sh data    add the fake contacts of data/phone.json, and one fake SMS from each that has a number
#
#   PHONE=pixel6a  Pixel 6a, Android 16 (default)
#   PHONE=small    small screen, Android 14, large text
set -euo pipefail

SDK="${ANDROID_HOME:-$HOME/android-sdk}"
case "${PHONE:-pixel6a}" in
  pixel6a)
    NAME="vta_pixel6a"; DEVICE="pixel_6a"; PORT=5580; FONT_SCALE=1.0
    IMAGE="system-images;android-36;google_apis_playstore;x86_64"
    RAM=6144 ;;                       # same as the real Pixel 6a
  small)
    NAME="vta_small"; DEVICE="small_phone"; PORT=5582; FONT_SCALE=1.5
    IMAGE="system-images;android-34;google_apis_playstore;x86_64"
    RAM=4096 ;;
  *) echo "Unknown PHONE: $PHONE (pixel6a or small)"; exit 1 ;;
esac
SERIAL="emulator-$PORT"

TOOLS="$SDK/cmdline-tools/latest/bin"
ADB="$SDK/platform-tools/adb"
EMULATOR="$SDK/emulator/emulator"
AVD_HOME="${ANDROID_AVD_HOME:-$HOME/.android/avd}"
CONFIG="$AVD_HOME/$NAME.avd/config.ini"
export ANDROID_HOME="$SDK" ANDROID_AVD_HOME="$AVD_HOME"

set_config() {
  sed -i "/^$1[ ]*=/d" "$CONFIG"
  echo "$1=$2" >> "$CONFIG"
}

setup() {
  [ -w /dev/kvm ] || { echo "No access to /dev/kvm: turn on virtualization in the BIOS."; exit 1; }
  "$TOOLS/sdkmanager" --sdk_root="$SDK" "emulator" "platform-tools" "$IMAGE"
  if [ -f "$CONFIG" ]; then
    echo "$NAME already exists, kept as is."
    return
  fi
  mkdir -p "$AVD_HOME"
  echo no | "$TOOLS/avdmanager" create avd -n "$NAME" -k "$IMAGE" -d "$DEVICE"
  set_config hw.ramSize "$RAM"
  set_config disk.dataPartition.size 16G
  set_config hw.keyboard yes
}

is_running() { "$ADB" -s "$SERIAL" get-state >/dev/null 2>&1; }

start() {
  if is_running; then echo "Already running: $SERIAL"; return; fi
  local args=(-avd "$NAME" -port "$PORT" -no-boot-anim -gpu auto "$@")
  if [ -n "${HEADLESS:-}" ]; then args+=(-no-window -no-audio); fi
  setsid nohup "$EMULATOR" "${args[@]}" > "$AVD_HOME/$NAME.log" 2>&1 < /dev/null &
  local i
  for i in $(seq 1 120); do
    if [ "$("$ADB" -s "$SERIAL" shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')" = 1 ]; then
      # Set at each start, because reset erases it
      "$ADB" -s "$SERIAL" shell settings put system font_scale "$FONT_SCALE"
      echo "Ready: $SERIAL"
      return
    fi
    sleep 2
  done
  echo "Did not start within 4 minutes. Log: $AVD_HOME/$NAME.log"
  exit 1
}

stop() {
  if ! is_running; then echo "Not running."; return; fi
  "$ADB" -s "$SERIAL" emu kill
  local i
  for i in $(seq 1 30); do is_running || { echo "Stopped."; return; }; sleep 1; done
  echo "Still running after 30 seconds."
  exit 1
}

# Contacts already on the phone are skipped, so this can run twice.
data() {
  is_running || { echo "Not running: start it first."; exit 1; }
  python3 - "$ADB" "$SERIAL" "$(dirname "$0")/../data/phone.json" <<'PY'
import json, re, shlex, subprocess, sys

adb, serial, path = sys.argv[1:]

def shell(*args):
    command = " ".join(shlex.quote(a) for a in args)
    done = subprocess.run([adb, "-s", serial, "shell", command],
                          check=True, capture_output=True, text=True)
    if "Error" in done.stdout + done.stderr:
        sys.exit(done.stdout + done.stderr)
    return done.stdout

RAW = "content://com.android.contacts/raw_contacts"
DATA = "content://com.android.contacts/data"

for contact in json.load(open(path))["contacts"]:
    name, phone = contact["name"], contact["phone"]
    if f"display_name={name}\n" in shell("content", "query", "--uri", RAW, "--projection", "display_name"):
        print(f"{name}: already there")
        continue
    shell("content", "insert", "--uri", RAW, "--bind", "account_type:n:", "--bind", "account_name:n:")
    rows = shell("content", "query", "--uri", RAW, "--projection", "_id")
    raw_id = max(int(i) for i in re.findall(r"_id=(\d+)", rows))
    for kind, value in (("name", name), ("phone_v2", phone)):
        if value is None:   # a contact without a number
            continue
        shell("content", "insert", "--uri", DATA, "--bind", f"raw_contact_id:i:{raw_id}",
              "--bind", f"mimetype:s:vnd.android.cursor.item/{kind}", "--bind", f"data1:s:{value}")
    if phone:
        subprocess.run([adb, "-s", serial, "emu", "sms", "send", phone, f"Hello, this is {name}"],
                       check=True, capture_output=True)
    print(f"{name}: added")
PY
}

case "${1:-}" in
  setup) setup ;;
  start) start ;;
  stop)  stop ;;
  reset) stop; start -wipe-data ;;
  data)  data ;;
  *) grep '^#  ' "$0"; exit 1 ;;
esac
