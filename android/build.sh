#!/bin/bash
# Build an unsigned Play bundle and a locally signed test APK from the same module.
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
T="$PWD/.runtime/android-build"
O="$PWD/releases"
B=$(mktemp -d "$T/work.XXXXXXXX")
mkdir -p "$O" "$B"/{classes,dex,base/manifest,base/dex}
python3 -B android/assets.py "$B/base/assets"
"$T/aapt2" compile --dir android/res -o "$B/res.zip"
"$T/aapt2" link --proto-format -o "$B/base.apk" -I "$T/android.jar" --manifest android/AndroidManifest.xml --min-sdk-version 28 --target-sdk-version 36 "$B/res.zip"
java -Xmx256m -m jdk.compiler/com.sun.tools.javac.Main -source 8 -target 8 -encoding UTF-8 -classpath "$T/android.jar" -d "$B/classes" android/MainActivity.java
java -Xmx384m -cp "$T/r8.jar" com.android.tools.r8.D8 --min-api 28 --lib "$T/android.jar" --output "$B/base/dex" "$B"/classes/ai/ritik/workspace/*.class
unzip -q "$B/base.apk" -d "$B/compiled"
cp "$B/compiled/AndroidManifest.xml" "$B/base/manifest/"
cp -R "$B/compiled/res" "$B/compiled/resources.pb" "$B/base/"
(cd "$B/base" && zip -q -r "$B/base.zip" .)
bundle() { java -Xmx384m -jar "$T/bundletool.jar" "$@"; }
bundle build-bundle --modules="$B/base.zip" --output="$B/Ritik-AI-unsigned.aab"
bundle validate --bundle="$B/Ritik-AI-unsigned.aab"
# This certificate is for local testing only. Release signing belongs to the publisher.
if [ ! -f "$T/test.p12" ]; then
  python3 -c 'import secrets;print(secrets.token_urlsafe(32))' >"$T/test.pass"
  keytool -genkeypair -storetype PKCS12 -keystore "$T/test.p12" -storepass:file "$T/test.pass" -alias ritik-test -dname "CN=Ritik AI Local Test" -keyalg RSA -keysize 3072 -validity 3650 >/dev/null
fi
bundle build-apks --mode=universal --bundle="$B/Ritik-AI-unsigned.aab" --output="$B/test.apks" --ks="$T/test.p12" --ks-key-alias=ritik-test --ks-pass="file:$T/test.pass" --key-pass="file:$T/test.pass" --aapt2="$T/aapt2"
unzip -p "$B/test.apks" universal.apk >"$B/Ritik-AI-test.apk"
java -m jdk.compiler/com.sun.tools.javac.Main -classpath "$T/apksigner.jar" -d "$B" android/Verify.java
java -cp "$B:$T/apksigner.jar" Verify "$B/Ritik-AI-test.apk"
"$T/aapt2" dump badging "$B/Ritik-AI-test.apk" >"$B/badging.txt"
grep -E '^(package:|targetSdkVersion:|sdkVersion:|application-label:|uses-permission:|launchable-activity:)' "$B/badging.txt"
cp "$B"/Ritik-AI-* "$O/"
printf '%s\n' "$B" >"$T/latest"
(cd "$O" && sha256sum Ritik-AI-test.apk Ritik-AI-unsigned.aab > android.sha256 && sha256sum -c android.sha256)
