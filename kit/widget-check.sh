#!/system/bin/sh
# Runs on the phone, started by "Update Gist.bat": presses World and India in the Gist widget and films the screen meanwhile.
P=app.dispatch.news
D=/data/local/tmp
rm -f $D/gist.mp4 $D/gist.xml
box() {
  tr '>' '\n' < $D/gist.xml | grep "\"$P:id/$1\"" | head -n 1 | sed -E 's/.* bounds="\[([0-9]+),([0-9]+)\]\[([0-9]+),([0-9]+)\]".*/\1 \2 \3 \4/'
}
middle() { echo "$((($1 + $3) / 2)) $((($2 + $4) / 2))"; }
look() {
  uiautomator dump $D/gist.xml > /dev/null 2>&1
  W=$(box tab_world); I=$(box tab_india); L=$(box list)
  rm -f $D/gist.xml
  [ -n "$W" ] && [ -n "$I" ]
}
set -- $(wm size | tail -n 1 | sed -E 's/.* ([0-9]+)x([0-9]+).*/\1 \2/')
right=$(($1 * 88 / 100)); left=$(($1 * 12 / 100)); low=$(($2 * 72 / 100))
input keyevent KEYCODE_WAKEUP
input keyevent KEYCODE_HOME
sleep 3
found=
if look; then found=1; else
  # the first home screen, and then one after the other
  input keyevent KEYCODE_HOME
  sleep 2
  for n in 1 2 3 4 5; do
    if look; then found=1; break; fi
    input swipe $right $low $left $low 180
    sleep 2
  done
fi
if [ -z "$found" ]; then
  echo "widget check: no Gist widget found on the home screens, or the phone is locked"
  exit 1
fi
echo "widget check: world $W india $I list $L screen $1 $2"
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
