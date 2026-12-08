#!/usr/bin/env bash
# Pokrece se sa maca, iz projekat1:
#   bash faza3/backfill.sh                    samo sati koji fale (ima ih u raw, nema u postgres-u)
#   bash faza3/backfill.sh --sve              svi sati iz raw (kad se promeni clean.py)
#   bash faza3/backfill.sh --samo-aggregate   samo aggregate za sve dane (kad se menja samo aggregate.py)
set -euo pipefail

MODE=${1:-}

# svi date=.../hour=... iz raw (sve tri vrste)
RAW=$(aws s3 ls s3://bluesky/raw/ --recursive --profile minio |
    grep -o 'date=[0-9-]*/hour=[0-9]*' | sort -u)

# sat koji nifi jos pise se preskace
NOW=$(date -u +date=%Y-%m-%d/hour=%H)
RAW=$(echo "$RAW" | grep -vx "$NOW" || true)

if [ "$MODE" = "--samo-aggregate" ]; then
    TODO=""
    DAYS=$(echo "$RAW" | grep -o 'date=[0-9-]*' | sort -u)
elif [ "$MODE" = "--sve" ]; then
    TODO=$RAW
    DAYS=$(echo "$RAW" | grep -o 'date=[0-9-]*' | sort -u)
else
    # sati koji su vec obradjeni (imaju red u dq_batch_hourly), u istom obliku kao raw
    # (upit ide kroz stdin, da ne treba escape navodnika)
    DONE=$(docker compose exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tA' <<'SQL'
SELECT DISTINCT 'date=' || event_date || '/hour=' || lpad(event_hour::text, 2, '0')
FROM history.dq_batch_hourly;
SQL
)
    # ima u raw, a nema u postgres-u
    TODO=$(echo "$RAW" | grep -vxF -f <(echo "$DONE") || true)
    # aggregate samo za dane u kojima ima nesto novo
    DAYS=$(echo "$TODO" | grep -o 'date=[0-9-]*' | sort -u || true)
fi

if [ -z "$TODO" ] && [ -z "$DAYS" ]; then
    echo "nema sta da se obradi"
    exit 0
fi

for part in $TODO; do
    d=${part#date=}
    d=${d%%/*}
    h=${part##*hour=}
    echo "=== clean $d $h"
    docker compose exec -T submit bash /opt/app/submit.sh jobs/clean.py --date "$d" --hour "$((10#$h))"
done

for d in $DAYS; do
    d=${d#date=}
    echo "=== aggregate $d"
    docker compose exec -T submit bash /opt/app/submit.sh jobs/aggregate.py --date "$d"
done
