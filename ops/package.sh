#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
. ./ops/release-env.sh
umask 077
mkdir -p backups
out="backups/studio-source-$(date -u +%Y%m%dT%H%M%SZ).tar.gz"
# Keep the release private on disk. Make archive metadata independent of the builder.
tar --sort=name --owner=0 --group=0 --numeric-owner --mtime="@$SOURCE_DATE_EPOCH" --mode='u=rwX,go=rX' \
  --exclude='__pycache__' --exclude='node_modules' --exclude='*.pyc' --exclude='*.gpg' --exclude='*.key' --exclude='*.pem' --exclude='*.db' -czf "$out" \
  *.py *.sql *.md *.desktop *.sh .env.example .gitignore requirements-linux-py312.txt \
  site android tests docs ops .github/workflows catalog.json
sha256sum "$out"
