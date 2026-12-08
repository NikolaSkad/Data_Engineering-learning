#!/usr/bin/env bash
# Pokrece se sa maca, iz projekat1:
#   bash faza3/backfill.sh                    clean + aggregate
#   bash faza3/backfill.sh --samo-aggregate   preskace clean (kad se menja samo aggregate.py)
# clean.py za svaki sat koji postoji u raw, pa aggregate.py jednom po danu
set -euo pipefail

SKIP_CLEAN=false
[ "${1:-}" = "--samo-aggregate" ] && SKIP_CLEAN=true

# svi date=.../hour=... iz raw (sve tri vrste)
PARTS=$(aws s3 ls s3://bluesky/raw/ --recursive --profile minio |
    grep -o 'date=[0-9-]*/hour=[0-9]*' | sort -u)

# sat koji nifi jos pise se preskace
NOW=$(date -u +date=%Y-%m-%d/hour=%H)

for part in $PARTS; do
    $SKIP_CLEAN && break
    if [ "$part" = "$NOW" ]; then
        echo "preskacem $part (jos se upisuje)"
        continue
    fi
    d=${part#date=}
    d=${d%%/*}
    h=${part##*hour=}
    echo "=== clean $d $h"
    docker compose exec -T submit bash /opt/app/submit.sh jobs/clean.py --date "$d" --hour "$((10#$h))"
done

for d in $(echo "$PARTS" | grep -o 'date=[0-9-]*' | sort -u); do
    d=${d#date=}
    echo "=== aggregate $d"
    docker compose exec -T submit bash /opt/app/submit.sh jobs/aggregate.py --date "$d"
done
