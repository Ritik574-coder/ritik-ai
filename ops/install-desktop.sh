#!/bin/sh
# Register the current checkout under its own app ID to invalidate legacy Shell icons.
set -eu
cd "$(dirname "$0")/.."
base=$(pwd -P)
apps="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
install -d "$apps"
target="$apps/ritik-ai.desktop"
old="$apps/ritik-voice-studio.desktop"
desktop=$(mktemp)
trap 'rm -f "$desktop"' EXIT
mkdir -p backups
stamp=$(date -u +%Y%m%dT%H%M%SZ)
if [ -e "$target" ]; then
  cp -p "$target" "backups/menu-ritik-ai-$stamp.desktop"
fi
sed \
  -e "s|^Exec=.*|Exec=/usr/bin/python3 -B \"$base/studio.py\" --open|" \
  -e "s|^Icon=.*|Icon=$base/site/ritik-ai.svg|" \
  ritik-ai.desktop > "$desktop"
desktop-file-validate "$desktop"
install -m644 "$desktop" "$target"
if [ -f "$old" ] && grep -Fxq "Exec=/usr/bin/python3 -B $base/studio.py --open" "$old"; then
  mv "$old" "backups/menu-legacy-$stamp.desktop"
fi
update-desktop-database "$apps"
