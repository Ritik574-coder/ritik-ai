#!/bin/bash
# Project-local Android packaging tools. No global SDK registration.
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
root="$PWD"
mkdir -p .runtime/android-build
cd .runtime/android-build
while read -r name url; do
  if [ ! -f "$name" ]; then
    curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' --max-time 300 "$url" -o "$name.part"
    mv "$name.part" "$name"
  fi
done <"$root/android/tools.urls"
base64 --decode api.txt >android.jar
head -n5 "$root/android/tools.sha256" | sha256sum -c -
unzip -p aapt2.jar aapt2 >aapt2
sha256sum -c "$root/android/tools.sha256"
chmod 700 aapt2
./aapt2 version
java -jar bundletool.jar version
