#!/system/bin/sh
# Runs on the phone, started by "Update Gist.bat": presses World and India in the Gist widget and films the screen meanwhile.
P=app.dispatch.news
D=/data/local/tmp
rm -f $D/gist.mp4 $D/gist.xml
input keyevent KEYCODE_WAKEUP
input keyevent KEYCODE_HOME
sleep 3
uiautomator dump $D/gist.xml > /dev/null 2>&1
box() {
  tr '>' '\n' < $D/gist.xml | grep "\"$P:id/$1\"" | head -n 1 | sed -E 's/.* bounds="\[([0-9]+),([0-9]+)\]\[([0-9]+),([0-9]+)\]".*/\1 \2 \3 \4/'
}
middle() { echo "$((($1 + $3) / 2)) $((($2 + $4) / 2))"; }
W=$(box tab_world); I=$(box tab_india); L=$(box list)
rm -f $D/gist.xml
if [ -z "$W" ] || [ -z "$I" ]; then
  echo "widget check: no Gist widget on the first home screen, or the phone is locked"
  exit 1
fi
echo "widget check: world $W india $I list $L screen $(wm size | tail -n 1)"
w=$(middle $W); i=$(middle $I)
screenrecord --time-limit 16 --bit-rate 8000000 $D/gist.mp4 &
sleep 2
input tap $i; sleep 1.5; input tap $w; sleep 1.5
input tap $i; input tap $w; input tap $i; sleep 1.5
if [ -n "$L" ]; then
  set -- $L
  x=$((($1 + $3) / 2))
  input swipe $x $(($4 - 80)) $x $(($2 + 60)) 250
  sleep 1.5
fi
input tap $w
wait
echo "widget check: filmed, $(ls -l $D/gist.mp4 2> /dev/null | tr -s ' ' | cut -d ' ' -f 5) bytes"
