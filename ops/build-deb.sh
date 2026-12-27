#!/bin/sh
# Build without installing system packages or copying private runtime or user data.
set -eu
cd "$(dirname "$0")/.."
. ./ops/release-env.sh
umask 022
mkdir -p releases
build=$(mktemp -d)
trap 'rm -rf -- "$build"' EXIT
target="$build/usr/lib/ritik-ai"
mkdir -p "$target" "$build/DEBIAN" "$build/usr/bin" "$build/usr/share/applications"
cp ./*.py ./*.sql catalog.json "$target/"
cp -R site "$target/site"
mkdir -p "$target/ops"
cp ops/recovery-drill.py "$target/ops/"
find "$target" -type f -exec chmod 644 {} +
cat >"$build/usr/bin/ritik-ai" <<'SCRIPT'
#!/bin/sh
set -eu
umask 077
if [ -z "${STUDIO_HOME:-}" ]; then
  if [ -f "$HOME/Documents/VoiceStudio/.studio/studio.db" ]; then
    STUDIO_HOME="$HOME/Documents/VoiceStudio/.studio"
  else
    STUDIO_HOME="${XDG_DATA_HOME:-$HOME/.local/share}/ritik-ai"
  fi
  export STUDIO_HOME
fi
exec /usr/bin/python3 -B /usr/lib/ritik-ai/studio.py --open
SCRIPT
chmod 755 "$build/usr/bin/ritik-ai"
sed -e 's@^Exec=.*@Exec=/usr/bin/ritik-ai@' -e 's@^Icon=.*@Icon=/usr/lib/ritik-ai/site/ritik-ai.svg@' ritik-ai.desktop > "$build/usr/share/applications/ritik-ai.desktop"
desktop-file-validate "$build/usr/share/applications/ritik-ai.desktop"
cat > "$build/DEBIAN/control" <<CONTROL
Package: ritik-ai
Version: 1.2.0-1
Architecture: all
Section: utils
Priority: optional
Maintainer: Ritik AI <maintainer@localhost>
Depends: python3 (>= 3.12), python3-gi, gir1.2-gtk-3.0, gir1.2-webkit2-4.1, gir1.2-secret-1, gnome-keyring, python3-pil, libseccomp2, ffmpeg, libmp3lame0, poppler-utils, fonts-noto-core, gnupg, ca-certificates
Description: Ritik AI personal desktop workspace
 Chat, research, tasks, data engineering, voice and video in a local GTK window.
CONTROL
# Normalize the entire package tree even if the checkout or caller is private.
find "$build" -type d -exec chmod 755 {} +
find "$build" -exec touch -h -d "@$SOURCE_DATE_EPOCH" {} +
dpkg-deb --root-owner-group --build "$build" releases/ritik-ai_1.2.0-1_all.deb
(cd releases && sha256sum ritik-ai_1.2.0-1_all.deb > desktop.sha256)
