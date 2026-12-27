#!/bin/sh
# Optional Linux x86-64 Python 3.12 build. Prefer the distribution packages.
set -eu
cd "$(dirname "$0")/.."
test "$(uname -m)" = x86_64
test "$(python3 -c 'import sys; print(sys.version_info[:2])')" = '(3, 12)'
temp=$(mktemp -d)
trap 'rm -rf -- "$temp"' EXIT
name=ffmpeg-n9.1-latest-linux64-gpl-9.1
curl -fLsS --proto '=https' --max-time 300 "https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/download/latest/$name.tar.xz" -o "$temp/build"
echo "28a938bd456d294996d8b3ec2cd39202d22242a97cae792b0148657827638b62  $temp/build" | sha256sum -c -
mkdir -p .runtime/media91
tar -xJf "$temp/build" --strip-components=1 -C .runtime/media91 "$name/bin/ffmpeg" "$name/LICENSE.txt"
python3 -m pip install --target .runtime/imaging --no-deps --only-binary=:all: --require-hashes -r requirements-linux-py312.txt
