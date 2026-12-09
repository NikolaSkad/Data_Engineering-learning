#!/usr/bin/env bash
# Pokrece cron svaki sat (ili rucno), iz bilo kog foldera:
#   bash faza3_4/run_batch.sh                  prethodni pun sat (UTC)
#   bash faza3_4/run_batch.sh 2026-12-08 19    zadati sat
# clean.py za taj sat, pa aggregate.py za taj dan. Log: local/logs/batch.log
set -euo pipefail

# cron krece iz home-a i nema moj PATH
cd "$(dirname "$0")/.."
export PATH="$HOME/.docker/bin:/usr/local/bin:/opt/homebrew/bin:$PATH"

# sve sto se ispise ide i u log (i na ekran kad se pokrene rucno)
mkdir -p local/logs
exec > >(tee -a local/logs/batch.log) 2>&1

if [ $# -eq 2 ]; then
    d=$1
    h=$2
elif [ $# -ne 0 ]; then
    echo "treba 0 ili 2 argumenta (dan sat), dobio $#: $*"
    exit 1
else
    # dan i sat iz istog trenutka (pre sat vremena), da u 00:15 bude juce 23h
    d=$(date -u -v-1H +%Y-%m-%d)
    h=$(date -u -v-1H +%H)
fi
# 00 -> 0, inace bash 08 i 09 cita kao oktalni broj
h=$((10#$h))

# samo jedno pokretanje u isto vreme (mkdir uspe samo jednom)
LOCK=/tmp/bluesky_batch.lock
if ! mkdir "$LOCK" 2>/dev/null; then
    echo "$(date -u '+%F %T') vec radi drugo pokretanje, preskacem $d $h"
    exit 1
fi
trap 'rmdir "$LOCK"' EXIT

echo "$(date -u '+%F %T') start $d $h"
# vreme pocetka, da backfill zna da li je posle stigao jos neki fajl za ovaj sat
t=$(date -u +%Y-%m-%dT%H:%M:%S)

# aggregate krece samo ako je clean uspeo (set -e)
docker compose exec -T submit bash /opt/app/submit.sh jobs/clean.py --date "$d" --hour "$h"
printf 'date=%s/hour=%02d %s\n' "$d" "$h" "$t" >> local/logs/obradjeno.txt
docker compose exec -T submit bash /opt/app/submit.sh jobs/aggregate.py --date "$d"

echo "$(date -u '+%F %T') kraj $d $h"
