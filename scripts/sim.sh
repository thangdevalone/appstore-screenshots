#!/usr/bin/env bash
# Tiện ích chụp màn hình app trên iOS Simulator / Android emulator cho ảnh App Store.
#   sim.sh prepare [udid]          bật máy (nếu tắt), thanh trạng thái 9:41 pin đầy, chế độ sáng
#   sim.sh shot <out.png> [udid]   chụp nguyên màn (iPhone 17 Pro: 1206x2622)
#   sim.sh open <url> [udid]       mở deep link (đi thẳng tới màn cần chụp)
#   sim.sh launch <bundle> [udid]  mở lại app
#   sim.sh install <App.app> [udid]
#   sim.sh dark|light [udid]       đổi giao diện
#   sim.sh reset [udid]            trả thanh trạng thái về bình thường
#   sim.sh android-prepare | android-shot <out.png>
set -euo pipefail
cmd=${1:-}; shift || true
dev() { echo "${1:-booted}"; }
case "$cmd" in
  prepare)
    D=$(dev "${1:-}")
    if [ "$D" != booted ]; then xcrun simctl boot "$D" 2>/dev/null || true; xcrun simctl bootstatus "$D" -b >/dev/null; fi
    xcrun simctl status_bar "$D" override --time "9:41" --dataNetwork wifi --wifiMode active --wifiBars 3 \
      --cellularMode active --cellularBars 4 --batteryState charged --batteryLevel 100
    xcrun simctl ui "$D" appearance light ;;
  shot)    mkdir -p "$(dirname "$1")"; xcrun simctl io "$(dev "${2:-}")" screenshot --type=png "$1" >/dev/null && echo "$1" ;;
  open)    xcrun simctl openurl "$(dev "${2:-}")" "$1" ;;
  launch)  xcrun simctl terminate "$(dev "${2:-}")" "$1" 2>/dev/null || true; xcrun simctl launch "$(dev "${2:-}")" "$1" ;;
  install) xcrun simctl install "$(dev "${2:-}")" "$1" ;;
  dark|light) xcrun simctl ui "$(dev "${1:-}")" appearance "$cmd" ;;
  reset)   xcrun simctl status_bar "$(dev "${1:-}")" clear ;;
  android-prepare)
    adb shell settings put global sysui_demo_allowed 1
    for a in "clock -e hhmm 0941" "battery -e level 100 -e plugged false" "network -e wifi show -e level 4" \
             "network -e mobile show -e level 4" "notifications -e visible false"; do
      adb shell am broadcast -a com.android.systemui.demo -e command $a >/dev/null; done ;;
  android-shot) mkdir -p "$(dirname "$1")"; adb exec-out screencap -p > "$1" && echo "$1" ;;
  *) sed -n '2,12p' "$0"; exit 1 ;;
esac
