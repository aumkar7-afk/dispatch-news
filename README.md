# Gist

A free news reader with a home screen widget and alerts. It reads the RSS feeds of about 25 outlets every 8 minutes, works
out which reports belong to the same story, and ranks stories by how many outlets cover them. Everything runs on GitHub's
free servers and on the phone. No accounts, no keys, no AI service, nothing on your computer.

- App: https://aumkar7-afk.github.io/dispatch-news/ (works in any browser)
- Android app with widget and alerts: https://github.com/aumkar7-afk/dispatch-news/releases/tag/apk-latest

## What you get

- **Brief:** the biggest stories since you last looked, at most 12, then "You're caught up". Each opens into the story so far
  and the newest report from each outlet. **Listen** reads it aloud, also with the screen off.
- **World, India, Saved:** everything, newest first, with topics, search and muting.
- **Alerts** (Android app): a pop-up when several outlets jump on a story. A morning and an evening brief. Words you follow,
  such as a company or a city. Quiet hours. All of it is in Settings.
- **Widget:** the most important headlines for World and India, in the colours of the app.
- **Reader:** articles open as clean text in the colours of the app. The publisher's own page is one tap away.
- **Hindi stories in English:** translated on GitHub's machine with Meta's NLLB model (free for non-commercial use).

## How it works

A GitHub Actions job (`.github/workflows/update.yml`) runs three scripts and publishes the result with the app on GitHub Pages:

1. `scripts/fetch.py` reads the feeds in `sources.json`.
2. `scripts/translate.py` translates new Hindi stories.
3. `scripts/publish.py` groups and ranks (`scripts/stories.py`) and writes the files in `site/data/`.

One run does this every 8 minutes for about four hours, then starts the next run, which takes over without a gap. If a run dies,
a new one starts by itself. The schedule in the workflow is the second backup.

The phone reads `alerts.json` (about 6 KB) every 15 minutes while you are awake and decides on its own what to show
(`android/java/AlertRules.java`). So an alert usually comes 10 to 30 minutes after the first outlets report something. It uses exact
alarms, because on Android 17 only those come with a few seconds of network while the phone sleeps.

## Things you may want to change

| What | Where | Reaches the phone |
| --- | --- | --- |
| Add, fix or switch off a source | `sources.json` | by itself, about 2 minutes after a push |
| How big a story must be to alert | `LEVELS` in `scripts/stories.py` | by itself |
| Alerts a day, gaps between them, how often the phone looks | `RULES` in `scripts/publish.py` | by itself |
| The app itself (`site/`) | any file there | by itself, the next time the app opens |
| Alerts, widget, reader (`android/`) | then run **Build Android APK** | needs an update of the Android app |

## Updating the Android app

1. Actions > **Build Android APK** > Run workflow. It builds the app, tries it out on a virtual phone, and only publishes it when
   everything works. About 15 minutes, on two virtual phones at once. Pictures and a report of that trial are in the release `phone-test`.
2. On the laptop, run `Update Gist.bat` (cable or Wi-Fi). Settings and saved stories stay.

The app can also update itself, but not while Advanced Protection is on: that switches off installs by apps. Updates from the laptop are allowed.

The app is signed with a key that lives in this repository's Actions cache (`gist-signing-key-v1`). Every update run touches it, so
it does not expire. The build stops if the key ever changes, because phones refuse an update with another key.

## When something is wrong

- **Which sources fail?** Tap the line with "Updated ..." at the top of the app.
- **The news is hours old:** Actions > Update news > Run workflow. GitHub pauses scheduled jobs after 60 days without activity. The
  workflow makes a small commit every 20 days to prevent that.
- **No alerts, or late ones:** Settings in the app shows when the phone last looked. If Android blocks alerts or holds the app back, the
  same place says so and has a button to fix it.
- **Alerts arrive silently in a "News" bundle:** Android settings > Notifications > Notification organizer > leave Gist out. (The Pixel 9a
  does not have this feature.)

## Tests

`python -m unittest discover -s tests`, `node --test tests/app.test.js`, `bash tests/java.sh`, and `tests/phone.py` for the Android app.

## Limits

- Stories that several outlets cover stay for 72 hours, single reports for about a day. Saved stories stay on your phone.
- Grouping works by the words in headlines. It is right most of the time, not always.
- Pictures load straight from the publishers. You can turn them off in Settings.
