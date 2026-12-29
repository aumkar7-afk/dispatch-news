#!/usr/bin/env bash
# Starts a virtual phone with Android 17 on a GitHub runner and waits until it is ready. Its size is that of a Pixel 9a.
set -eu
echo 'KERNEL=="kvm", GROUP="kvm", MODE="0666", OPTIONS+="static_node=kvm"' | sudo tee /etc/udev/rules.d/99-kvm.rules > /dev/null
sudo udevadm control --reload-rules
sudo udevadm trigger --name-match=kvm
export ANDROID_AVD_HOME=$HOME/.android/avd
mkdir -p "$ANDROID_AVD_HOME"
TOOLS=$(ls -d "$ANDROID_HOME"/cmdline-tools/*/bin | sort -V | tail -1)
IMG=${1:-"system-images;android-37.0;google_apis;x86_64"}
yes 2>/dev/null | "$TOOLS/sdkmanager" --install emulator platform-tools "$IMG" > sdk.log 2>&1 || { tail -20 sdk.log; exit 1; }
echo no | "$TOOLS/avdmanager" create avd -n phone -k "$IMG" --force > avd.log 2>&1 || { cat avd.log; exit 1; }
CFG=$ANDROID_AVD_HOME/phone.avd/config.ini
sed -i -E '/^(hw\.lcd|hw\.ramSize|disk\.dataPartition|hw\.keyboard|showDeviceFrame|skin|hw\.gpu|hw\.cpu\.ncore)/d' "$CFG"
printf 'hw.lcd.width=1080\nhw.lcd.height=2424\nhw.lcd.density=420\nhw.ramSize=4096M\nhw.cpu.ncore=4\nhw.keyboard=yes\nhw.gpu.enabled=yes\nhw.gpu.mode=swiftshader_indirect\ndisk.dataPartition.size=6G\n' >> "$CFG"
nohup "$ANDROID_HOME/emulator/emulator" -avd phone -no-window -no-audio -no-boot-anim -no-snapshot -no-metrics -gpu swiftshader_indirect > emulator.log 2>&1 &
export PATH=$ANDROID_HOME/platform-tools:$PATH
[ -n "${GITHUB_PATH:-}" ] && echo "$ANDROID_HOME/platform-tools" >> "$GITHUB_PATH"
for i in $(seq 1 100); do
  if [ "$(timeout 10 adb shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')" = "1" ]; then
    echo "ready after about $((i * 4)) seconds: $(adb shell getprop ro.build.fingerprint)"
    exit 0
  fi
  if ! pgrep -f "avd phone" > /dev/null; then break; fi
  sleep 4
done
echo "the virtual phone did not start"
tail -60 emulator.log
exit 1
