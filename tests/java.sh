#!/usr/bin/env bash
# Runs the alert rules on this computer. Needs a JDK. The JSON library is the one Android's own is modelled on.
set -eu
cd "$(dirname "$0")/.."
OUT=$(mktemp -d)
curl -fsSL --retry 3 -o "$OUT/json.jar" https://repo1.maven.org/maven2/org/json/json/20250517/json-20250517.jar
javac -d "$OUT" -cp "$OUT/json.jar" android/java/AlertRules.java tests/AlertRulesTest.java
java -cp "$OUT:$OUT/json.jar" app.dispatch.news.AlertRulesTest
