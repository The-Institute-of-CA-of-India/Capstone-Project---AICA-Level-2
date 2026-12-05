#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
for PORT in 5173 5180 5199 8080 9099 4000 4400; do
 if lsof -nP -iTCP:$PORT -sTCP:LISTEN >/dev/null 2>&1; then
  echo "Port $PORT is in use. Stop your original KGV Office application first."
  exit 1
 fi
done
npm run build:local
npm run test:runtime
npm run test:backup
npm run test:locked
npm run test:reports
firebase emulators:exec --project demo-kgv-office --only auth,firestore "node scripts/seed-candidate.mjs && node scripts/test-boundary.mjs && npm run dev:local"
