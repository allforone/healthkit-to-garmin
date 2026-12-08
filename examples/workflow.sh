#!/usr/bin/env bash
# End-to-end migration workflow. Edit examples/.env.example and source it first.
set -euo pipefail

: "${HEALTHEXPORT_HOST:?Set HEALTHEXPORT_HOST to the IP shown in the HealthExport app}"
PORT="${HEALTHEXPORT_PORT:-8080}"
FROM_YEAR="${FROM_YEAR:-2010}"

hk2g fetch --host "$HEALTHEXPORT_HOST" --port "$PORT"
hk2g convert

if [[ "${GARMIN_CN:-0}" == "1" ]]; then
  hk2g login --cn
else
  hk2g login
fi

hk2g inventory --from-year "$FROM_YEAR"
hk2g plan --window 120
hk2g upload --dry-run
hk2g upload
