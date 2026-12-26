#!/usr/bin/env bash
# Creates and controls the test emulator (D35, D37).
# Android files stay outside the repo: the SDK in $ANDROID_HOME, the virtual phone in ~/.android/avd.
#
#   scripts/emulator.sh setup   install what is missing and create the virtual phone
#   scripts/emulator.sh start   start it and wait until it is ready (HEADLESS=1 for no window)
#   scripts/emulator.sh stop    shut it down
#   scripts/emulator.sh reset   start it again with everything erased
set -euo pipefail

SDK="${ANDROID_HOME:-$HOME/android-sdk}"
NAME="vta_pixel6a"
IMAGE="system-images;android-36;google_apis_playstore;x86_64"
PORT=5580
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
  echo no | "$TOOLS/avdmanager" create avd -n "$NAME" -k "$IMAGE" -d pixel_6a
  set_config hw.ramSize 6144          # same as the real Pixel 6a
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

case "${1:-}" in
  setup) setup ;;
  start) start ;;
  stop)  stop ;;
  reset) stop; start -wipe-data ;;
  *) grep '^#  ' "$0"; exit 1 ;;
esac
