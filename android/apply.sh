#!/usr/bin/env bash
# Adds the home screen widget and the Stack launcher icon to the Capacitor Android project.
# Run from the repo root after "npx cap add android". Needs APP_URL (the live site address, ending in a slash).
set -eu
A=apk/android/app/src/main
PKG=$A/java/app/dispatch/news
mkdir -p "$PKG" "$A/res/layout" "$A/res/xml" "$A/res/drawable"
for f in GistWidgetProvider GistWidgetService GistTheme GistThemePlugin UpdateManager UpdateJob InstallReceiver OpenLinkActivity ArticleActivity; do
  sed -e "s#__APP_URL__#$APP_URL#g" -e "s#__REPO__#${GITHUB_REPOSITORY:-aumkar7-afk/dispatch-news}#g" "android/$f.java" > "$PKG/$f.java"
done
cp android/widget_gist.xml android/widget_item.xml "$A/res/layout/"
cp android/gist_widget_info.xml "$A/res/xml/"
cp android/widget_bg.xml android/widget_pill.xml "$A/res/drawable/"
cat > "$PKG/MainActivity.java" <<'JAVA'
package app.dispatch.news;

import android.os.Bundle;

import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {
    @Override
    public void onCreate(Bundle savedInstanceState) {
        registerPlugin(GistThemePlugin.class);
        super.onCreate(savedInstanceState);
    }

    @Override
    public void onResume() {
        super.onResume();
        UpdateManager.onResume(getApplicationContext());
    }

    @Override
    public void onPause() {
        UpdateManager.visible = false;
        super.onPause();
    }
}
JAVA
python3 - <<'PY'
p = 'apk/android/app/src/main/AndroidManifest.xml'
s = open(p).read()
snip = open('android/manifest-snippet.xml').read()
if 'GistWidgetProvider' not in s:
    s = s.replace('</application>', snip + '    </application>')
for perm in ('REQUEST_INSTALL_PACKAGES', 'UPDATE_PACKAGES_WITHOUT_USER_ACTION', 'ACCESS_NETWORK_STATE'):
    if perm not in s:
        s = s.replace('<application', '<uses-permission android:name="android.permission.' + perm + '" />\n    <application', 1)
open(p, 'w').write(s)
PY
grep -c GistWidgetProvider "$A/AndroidManifest.xml"
grep uses-permission "$A/AndroidManifest.xml"
sed -i -E "s/versionCode [0-9]+/versionCode ${GITHUB_RUN_NUMBER:-1}/; s/versionName \"[^\"]*\"/versionName \"1.${GITHUB_RUN_NUMBER:-1}\"/" apk/android/app/build.gradle
grep -n "versionCode\|versionName" apk/android/app/build.gradle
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
mkdir -p "$A/assets"
cp android/ad_cosmetic.js android/reader.js "$A/assets/"
(cd apk && npm install --silent @mozilla/readability)
cp apk/node_modules/@mozilla/readability/Readability.js "$A/assets/Readability.js"
mkdir -p lists
getlist() { curl -fsSL --retry 3 --max-time 120 "$1" -o "lists/$2" || echo "could not fetch $2"; }
getlist https://easylist.to/easylist/easylist.txt easylist.txt
getlist https://easylist.to/easylist/easyprivacy.txt easyprivacy.txt
getlist https://secure.fanboy.co.nz/fanboy-annoyance.txt fanboy-annoyance.txt
getlist https://raw.githubusercontent.com/uBlockOrigin/uAssets/master/filters/filters.txt ubo-filters.txt
getlist "https://pgl.yoyo.org/adservers/serverlist.php?hostformat=nohtml&showintro=0&mimetype=plaintext" peterlowe.txt
node android/build_filters.js lists "$A/assets"
ls -l "$A/assets"
echo "widget and icon added"
