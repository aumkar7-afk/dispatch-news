# Gist

A free news reader. International and national headlines from public broadcasters and major newspapers,
refreshed about every 10 minutes by GitHub's servers. Nothing runs on your computer, and no AI tool
is needed to keep it going.

How it works: a GitHub Actions job reads the RSS feeds in `sources.json`, groups headlines about the same story,
and publishes the result with the app to GitHub Pages. The app is an installable web app (PWA).

## One-time setup (PowerShell, about 10 minutes)

1. Make a free account at github.com if you do not have one.
2. Go to github.com/new. Name the repository `dispatch-news`. Choose **Public** (free Pages hosting needs
   public on a free account). Do not add a README. Click Create.
3. Unzip this folder somewhere new, for example `C:\Users\YOU\dispatch-news`. Then in PowerShell:

```powershell
cd C:\Users\YOU\dispatch-news
git init
git add .
git commit -m "first version"
git branch -M main
git remote add origin https://github.com/YOUR-GITHUB-NAME/dispatch-news.git
git push -u origin main
```

   A browser window will ask you to sign in to GitHub. Do that there. Never paste a token anywhere.

4. In the repository on GitHub: **Settings > Pages > Build and deployment > Source: GitHub Actions**.
5. **Actions** tab > **Update news** > **Run workflow**. Wait about a minute for a green tick.
   (If the push already started a run that failed because Pages was off, just run it again.)
6. Your app is at `https://YOUR-GITHUB-NAME.github.io/dispatch-news/`. Open it on your phone and use
   "Add to Home screen" (Android Chrome: menu > Install app).

## Android app (APK)

Once the site works (step 6 above), build the APK on GitHub, with nothing installed on your PC:

1. Repository > **Actions** > **Build Android APK** > **Run workflow**. It takes about 5 to 8 minutes.
2. When it is green, open on your phone: `https://github.com/YOUR-GITHUB-NAME/dispatch-news/releases/download/apk-latest/Gist.apk`
3. Tap the downloaded file and allow "Install unknown apps" for your browser when asked. Play Protect may warn
   because the app is not from the Play Store. This is your own app, so choose to install anyway.

The app opens your live site, so feed and app changes appear without reinstalling. You only rebuild the APK if
you rename the repository. The APK is debug-signed with a fresh key on every build, so installing a newer APK
over an older one fails: uninstall first.

## Day to day

Nothing. It updates itself. The line under the tabs shows "Updated 12m ago · 41/45 sources". Tap it to see
which sources are failing.

## The only thing you may ever edit: sources.json

- Dead feed: tap the status line in the app, note the name, find it in `sources.json`, replace its `url`
  (the publisher's site usually has an "RSS" link in the footer) or set `"enabled": false`.
- Add a source: copy any line, change id, name, url, category.
- Then: `git add sources.json`, `git commit -m "feeds"`, `git push`. It redeploys on its own.

## If the app says the data is hours old

GitHub pauses scheduled jobs on a repo with no activity for 60 days. The workflow makes a small commit every
20 days to avoid that, but if it ever pauses: repository > Actions > Update news > **Enable workflow**, then **Run workflow**.

## Limits worth knowing

- "Real time" here means about 10 to 20 minutes. GitHub delays scheduled jobs when it is busy.
- Stories stay for 72 hours, then disappear. Saved stories stay on your phone.
- Story grouping is by headline wording. It misses some matches by design, to avoid merging different stories.
- Thumbnails load straight from the publishers. Turn them off in Settings to save data.
- Hindi feeds are included, but grouping only runs on English headlines.


## Features added later
- **Palettes and themes:** Settings > Palette (Tide, Wire, Ember, Violet, Graphite, Moss). Settings > Theme includes AMOLED black.
- **Hindi to English:** Hindi stories are translated in the update job (Argos Translate, free) and show a "Translated from Hindi" tag. Settings > Hindi stories switches back to the original. Machine translation is rough.
- **Phone alerts (optional, free):** install the ntfy app, subscribe to a private random topic, then add that topic as a repository secret named `NTFY_TOPIC` (Settings > Secrets and variables > Actions). You get a buzz when 3 or more outlets cover the same story. Without the secret nothing is sent.
- **Self-restarting updater:** GitHub sometimes skips scheduled runs, so each run starts the next one after about 7 minutes. The schedule stays as a backup. If updates ever stop, press Run workflow once on the Actions tab.
- **Accessibility:** skip link, 44px touch targets, text size setting, share button, high-contrast and reduced-motion support.
