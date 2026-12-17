#!/bin/bash
# Builds sara-speaker.apk with the Android command-line tools only (no Android Studio, no Gradle).
# Needs: Java 17 and the Android SDK (build-tools + platform). On a Mac with Homebrew:
#   brew install openjdk@17 && brew install --cask android-commandlinetools
#   sdkmanager "platforms;android-36" "build-tools;36.0.0"
# Install on the phone: ./build.sh install   (wireless debugging must be paired, see README)
set -euo pipefail
cd "$(dirname "$0")"

SDK="${ANDROID_HOME:-/opt/homebrew/share/android-commandlinetools}"
TOOLS="$SDK/build-tools/36.0.0"
JAR="$SDK/platforms/android-36/android.jar"
JAVA_HOME="${JAVA_HOME:-/opt/homebrew/opt/openjdk@17}"
OUT=build
KEY="$HOME/.android/debug.keystore"
export PATH="$JAVA_HOME/bin:$PATH"  # d8 and apksigner run on this Java

[ -f "$JAR" ] || { echo "Missing $JAR: run sdkmanager \"platforms;android-36\" \"build-tools;36.0.0\""; exit 1; }
rm -rf "$OUT" && mkdir -p "$OUT/classes" "$OUT/dex"

"$TOOLS/aapt2" link -o "$OUT/base.apk" --manifest AndroidManifest.xml -I "$JAR"
"$JAVA_HOME/bin/javac" -Xlint:-options -source 8 -target 8 -bootclasspath "$JAR" -d "$OUT/classes" \
  $(find src -name '*.java')
"$TOOLS/d8" --min-api 26 --lib "$JAR" --output "$OUT/dex" $(find "$OUT/classes" -name '*.class')
cp "$OUT/base.apk" "$OUT/unsigned.apk"
(cd "$OUT/dex" && zip -q ../unsigned.apk classes.dex)
"$TOOLS/zipalign" -f 4 "$OUT/unsigned.apk" "$OUT/aligned.apk"

if [ ! -f "$KEY" ]; then  # the standard Android debug key: fine for your own phone, not for a store
  mkdir -p "$(dirname "$KEY")"
  "$JAVA_HOME/bin/keytool" -genkeypair -keystore "$KEY" -storepass android -keypass android \
    -alias androiddebugkey -keyalg RSA -validity 10000 -dname "CN=Android Debug,O=Android,C=US" >/dev/null
fi
PATH="$JAVA_HOME/bin:$PATH" "$TOOLS/apksigner" sign --ks "$KEY" --ks-pass pass:android \
  --out sara-speaker.apk "$OUT/aligned.apk"
echo "Built android/sara-speaker.apk"

if [ "${1:-}" = "install" ]; then
  adb install -r sara-speaker.apk
  adb shell am start -n com.homebuddy.speaker/.MainActivity
fi
