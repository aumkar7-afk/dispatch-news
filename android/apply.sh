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
python3 -m pip install --quiet pillow || python3 -m pip install --quiet --break-system-packages pillow
python3 - <<'PY'
import os
from PIL import Image
A = 'apk/android/app/src/main/res'
src = Image.open('site/icons/icon-512.png').convert('RGBA')
for name, size in (('mdpi', 48), ('hdpi', 72), ('xhdpi', 96), ('xxhdpi', 144), ('xxxhdpi', 192)):
    d = os.path.join(A, 'mipmap-' + name)
    os.makedirs(d, exist_ok=True)
    im = src.resize((size, size), Image.LANCZOS)
    im.save(os.path.join(d, 'ic_launcher.png'))
    im.save(os.path.join(d, 'ic_launcher_round.png'))
PY
echo "widget and icon added"
