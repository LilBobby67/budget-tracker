#!/usr/bin/env bash
# Release gate on an emulator: upgrade from the published APK (if any), and a failed upgrade
# must leave a working app. Usage: android_smoke.sh new.apk [previous.apk]
set -euo pipefail
NEW="$1"
OLD="${2:-}"
PKG="${PKG:-com.lilbobby67.budget_tracker}"

launch() {
  adb logcat -c
  adb shell monkey -p "$PKG" -c android.intent.category.LAUNCHER 1 >/dev/null
  sleep 45
  adb shell pidof "$PKG" >/dev/null || { adb logcat -d | tail -200; echo "App is not running"; exit 1; }
  adb shell am force-stop "$PKG"
}

if [ -n "$OLD" ] && [ -f "$OLD" ]; then
  adb install "$OLD"
  launch
  adb install -r "$NEW"   # same signing key, data kept
else
  adb install "$NEW"
fi
launch
launch                    # reopen

# TEMPORARY, test branch only: what the app's own photo check wrote
adb root >/dev/null; sleep 5
report=$(adb shell "find /data/data/$PKG -name photo_check.txt -exec cat {} +" | tr -d '\r')
echo "$report"
echo "::notice title=Photo check::$(echo "$report" | awk '{printf "%s%%0A", $0}')"
echo "$report" | grep -q '^PHOTO_CHECK OK' || { echo 'Photo check failed'; exit 1; }

head -c 100000 "$NEW" > broken.apk
if adb install -r broken.apk; then echo "A broken APK was accepted"; exit 1; fi
launch
