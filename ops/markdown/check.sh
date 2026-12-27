#!/bin/sh
# Verify the bundled offline renderer without adding node_modules to the release.
set -eu
cd "$(dirname "$0")/../.."
dir=$(mktemp -d)
cp ops/markdown/package*.json "$dir"
npm ci --prefix "$dir" --ignore-scripts --no-fund
npm audit --prefix "$dir" --audit-level=moderate
sed '/^\/\/# sourceMappingURL=/d' "$dir/node_modules/markdown-it/dist/browser/markdown-it.esm.min.mjs" | cmp - site/markdown-it.js
