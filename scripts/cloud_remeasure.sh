#!/usr/bin/env bash
# RecallDesk — cloud re-measurement (Loop 3).
# Run the moment Park's Meko API key exists. The key is read from the
# environment only (MEKO_API_KEY) and never written to any file.
#   MEKO_API_KEY=... MEKO_DATAPACK_ID=recalldesk bash scripts/cloud_remeasure.sh
# Steps: verify() -> cloud benchmark -> cloud demo -> print the numbers
# to copy into docs/benchmark-cloud.json + README. Exits non-zero on
# any failure; never falls back to local mode silently.
set -euo pipefail
cd "$(dirname "$0")/.."

: "${MEKO_API_KEY:?MEKO_API_KEY is not set — Park must create a Meko account + API key first (cloud.mekodata.ai).}"
: "${MEKO_DATAPACK_ID:=recalldesk}"

echo "== 1. verify() =="
MEKO_MODE=cloud python3 -c "from app.meko_client import get_datapack; print(get_datapack('cloud').verify())"

echo "== 2. cloud benchmark (fresh cloud datapack state; see CLOUD_REMEASURE.md) =="
MEKO_MODE=cloud python3 -m app.benchmark --json docs/benchmark-cloud.json

echo "== 3. cloud demo =="
MEKO_MODE=cloud python3 -m app.demo --fresh

echo
echo "Done. Compare docs/benchmark-cloud.json against docs/benchmark-v0.4.json"
echo "(local) and update README + docs/SUBMISSION_GUIDE.md with the cloud"
echo "figures; keep the local figures labelled as local-mode estimates."
