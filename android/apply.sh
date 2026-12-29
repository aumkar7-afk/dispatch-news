#!/usr/bin/env bash
# Turns the plain Capacitor project into Gist: alerts, widget, article reader, updater, icon and start screen.
# Run from the repo root after "npx cap add android". Needs APP_URL (the live site address, ending in a slash).
set -eu
A=apk/android/app/src/main
PKG=$A/java/app/dispatch/news
mkdir -p "$PKG" "$A/assets/fonts"

for f in android/java/*.java; do
  sed -e "s#__APP_URL__#$APP_URL#g" -e "s#__REPO__#${GITHUB_REPOSITORY:-aumkar7-afk/dispatch-news}#g" "$f" > "$PKG/$(basename "$f")"
done
cp -r android/res/. "$A/res/"
cp android/assets/*.js "$A/assets/"
cp site/fonts/*.woff2 "$A/assets/fonts/"

# manifest: our screens and services, and the permissions they need
python3 - <<'PY'
p = 'apk/android/app/src/main/AndroidManifest.xml'
s = open(p).read()
if 'GistWidgetProvider' not in s:
    s = s.replace('</application>', open('android/manifest-snippet.xml').read() + '    </application>')
for perm in ('POST_NOTIFICATIONS', 'FOREGROUND_SERVICE', 'FOREGROUND_SERVICE_MEDIA_PLAYBACK', 'RECEIVE_BOOT_COMPLETED', 'ACCESS_NETWORK_STATE',
             'REQUEST_INSTALL_PACKAGES', 'UPDATE_PACKAGES_WITHOUT_USER_ACTION', 'REQUEST_IGNORE_BATTERY_OPTIMIZATIONS', 'USE_EXACT_ALARM'):
    name = '"android.permission.' + perm + '"'
    if name not in s:
        s = s.replace('<application', '<uses-permission android:name=' + name + ' />\n    <application', 1)
open(p, 'w').write(s)
PY

# start screen: one style for each page background in style.css (see GistThemePlugin.startScreen), instead of Capacitor's logo on white
python3 - <<'PY'
import re
css = open('site/style.css').read()
style = '''    <style name="%s" parent="Theme.SplashScreen">
        <item name="windowSplashScreenBackground">%s</item>
        <item name="windowSplashScreenAnimatedIcon">@mipmap/ic_launcher</item>
        <item name="postSplashScreenTheme">@style/AppTheme.NoActionBar</item>
    </style>
'''
colors = sorted({c.lower() for c in re.findall(r'--paper:\s*(#[0-9a-fA-F]{6})', css)})
assert len(colors) >= 10, colors
res = 'apk/android/app/src/main/res/values/'
open(res + 'gist_start.xml', 'w').write('<?xml version="1.0" encoding="utf-8"?>\n<resources>\n' + ''.join(style % ('Start_' + c[1:], c) for c in colors) + '</resources>\n')
s = open(res + 'styles.xml').read()
s, n = re.subn(r'\s*<style name="AppTheme.NoActionBarLaunch".*?</style>', '\n' + style.rstrip() % ('AppTheme.NoActionBarLaunch', '@color/gist_start'), s, flags=re.S)
assert n == 1
open(res + 'styles.xml', 'w').write(s)
PY
find "$A/res" -name splash.png -delete

# icon for Android 7 (newer phones use res/mipmap-anydpi-v26)
python3 -m pip install --quiet pillow || python3 -m pip install --quiet --break-system-packages pillow
python3 - <<'PY'
import os
from PIL import Image
src = Image.open('site/icons/icon-512.png').convert('RGBA')
for name, size in (('mdpi', 48), ('hdpi', 72), ('xhdpi', 96), ('xxhdpi', 144), ('xxxhdpi', 192)):
    d = os.path.join('apk/android/app/src/main/res', 'mipmap-' + name)
    os.makedirs(d, exist_ok=True)
    im = src.resize((size, size), Image.LANCZOS)
    for f in ('ic_launcher.png', 'ic_launcher_round.png'):
        im.save(os.path.join(d, f))
PY

# version = number of this build
sed -i -E "s/versionCode [0-9]+/versionCode ${GITHUB_RUN_NUMBER:-1}/; s/versionName \"[^\"]*\"/versionName \"1.${GITHUB_RUN_NUMBER:-1}\"/" apk/android/app/build.gradle
grep -n "versionCode\|versionName" apk/android/app/build.gradle

# article reader and ad blocking
(cd apk && npm install --silent @mozilla/readability@0.6)
cp apk/node_modules/@mozilla/readability/Readability.js "$A/assets/Readability.js"
mkdir -p lists
getlist() { curl -fsSL --retry 3 --max-time 120 "$1" -o "lists/$2" || echo "could not fetch $2"; }
getlist https://easylist.to/easylist/easylist.txt easylist.txt
getlist https://easylist.to/easylist/easyprivacy.txt easyprivacy.txt
getlist https://secure.fanboy.co.nz/fanboy-annoyance.txt fanboy-annoyance.txt
getlist https://raw.githubusercontent.com/uBlockOrigin/uAssets/master/filters/filters.txt ubo-filters.txt
getlist "https://pgl.yoyo.org/adservers/serverlist.php?hostformat=nohtml&showintro=0&mimetype=plaintext" peterlowe.txt
node android/build_filters.js lists "$A/assets"
ls -l "$A/assets" "$A/assets/fonts"
