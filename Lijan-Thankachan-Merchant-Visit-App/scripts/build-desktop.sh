#!/usr/bin/env bash
# Builds the static web app for the desktop shell (the /api route is server-only, so it is left out).
set -euo pipefail
cd "$(dirname "$0")/.."
mv src/app/api /tmp/merch-api-holdout
trap 'mv /tmp/merch-api-holdout src/app/api' EXIT
rm -rf out .next
DESKTOP=1 npx next build
rm -rf desktop/web && cp -r out desktop/web
echo "Static app copied to desktop/web"
