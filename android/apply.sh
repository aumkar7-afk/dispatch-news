#!/usr/bin/env bash
# Adds the home screen widget and the Stack launcher icon to the Capacitor Android project.
# Run from the repo root after "npx cap add android". Needs APP_URL (the live site address, ending in a slash).
set -eu
A=apk/android/app/src/main
PKG=$A/java/app/dispatch/news
mkdir -p "$PKG" "$A/res/layout" "$A/res/xml" "$A/res/drawable"
for f in GistWidgetProvider GistWidgetService OpenLinkActivity; do
  sed "s#__APP_URL__#$APP_URL#g" "android/$f.java" > "$PKG/$f.java"
done
cp android/widget_gist.xml android/widget_item.xml "$A/res/layout/"
cp android/gist_widget_info.xml "$A/res/xml/"
cp android/widget_bg.xml "$A/res/drawable/"
python3 - <<'PY'
p = 'apk/android/app/src/main/AndroidManifest.xml'
s = open(p).read()
snip = open('android/manifest-snippet.xml').read()
if 'GistWidgetProvider' not in s:
    s = s.replace('</application>', snip + '    </application>')
open(p, 'w').write(s)
PY
grep -c GistWidgetProvider "$A/AndroidManifest.xml"
rm -rf "$A/res/mipmap-anydpi-v26"
IM=convert
if command -v magick >/dev/null 2>&1; then IM=magick; fi
for d in mdpi:48 hdpi:72 xhdpi:96 xxhdpi:144 xxxhdpi:192; do
  n=$(echo "$d" | cut -d: -f1)
  z=$(echo "$d" | cut -d: -f2)
  mkdir -p "$A/res/mipmap-$n"
  $IM site/icons/icon-512.png -resize "$z"x"$z" "$A/res/mipmap-$n/ic_launcher.png"
  cp "$A/res/mipmap-$n/ic_launcher.png" "$A/res/mipmap-$n/ic_launcher_round.png"
done
echo "widget and icon added"
