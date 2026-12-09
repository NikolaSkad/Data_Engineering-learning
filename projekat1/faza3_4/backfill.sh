#!/usr/bin/env bash
# Pokrece se sa maca, iz projekat1:
#   bash faza3_4/backfill.sh                    sati koji fale (ima ih u raw, nema u postgres-u)
#                                             + sati u koje je stigao fajl posle obrade
#   bash faza3_4/backfill.sh --sve              svi sati iz raw (kad se promeni clean.py)
#   bash faza3_4/backfill.sh --samo-aggregate   samo aggregate za sve dane (kad se menja samo aggregate.py)
set -euo pipefail

MODE=${1:-}
STATE=local/logs/obradjeno.txt   # "date=.../hour=.. vreme pocetka obrade", pise ga i run_batch.sh
mkdir -p local/logs
touch "$STATE"

# isti lock kao run_batch.sh, da ne rade u isto vreme
LOCK=/tmp/bluesky_batch.lock
if ! mkdir "$LOCK" 2>/dev/null; then
    echo "vec radi drugo pokretanje"
    exit 1
fi
trap 'rmdir "$LOCK"' EXIT

# svi fajlovi iz raw: "date=.../hour=.. vreme upisa (UTC)"
FILES=$(aws s3api list-objects-v2 --bucket bluesky --prefix raw/ --profile minio \
    --query 'Contents[].[Key,LastModified]' --output text |
    awk 'match($1, /date=[0-9-]*\/hour=[0-9]*/) {print substr($1, RSTART, RLENGTH), substr($2, 1, 19)}')

# svi date=.../hour=... iz raw (sve tri vrste)
RAW=$(echo "$FILES" | awk '{print $1}' | sort -u)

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
    MISSING=$(echo "$RAW" | grep -vxF -f <(echo "$DONE") || true)

    # zakasneli: u folderu sata postoji fajl upisan posle pocetka poslednje obrade tog sata
    # (sati bez zapisa u $STATE su obradjeni pre nego sto je ovo uvedeno, njih ne diram)
    LATE=$(awk 'NR == FNR {done[$1] = $2; next}
                ($1 in done) && $2 > done[$1] {print $1}' "$STATE" <(echo "$FILES") |
        sort -u | grep -vx "$NOW" || true)
    [ -n "$LATE" ] && echo "zakasneli fajlovi za: $(echo $LATE)"

    TODO=$(printf '%s\n%s\n' "$MISSING" "$LATE" | grep . | sort -u || true)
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
    t=$(date -u +%Y-%m-%dT%H:%M:%S)
    docker compose exec -T submit bash /opt/app/submit.sh jobs/clean.py --date "$d" --hour "$((10#$h))"
    echo "$part $t" >> "$STATE"
done

for d in $DAYS; do
    d=${d#date=}
    echo "=== aggregate $d"
    docker compose exec -T submit bash /opt/app/submit.sh jobs/aggregate.py --date "$d"
done
