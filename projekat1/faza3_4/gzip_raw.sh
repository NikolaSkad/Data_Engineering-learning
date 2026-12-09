#!/usr/bin/env bash
# Stari .json u raw pretvara u .json.gz (NiFi od 7b pise samo .json.gz).
# Pokrece se sa maca, iz projekat1:
#   bash faza3_4/gzip_raw.sh --dry-run                    samo ispise sta bi radio
#   bash faza3_4/gzip_raw.sh raw/app.bsky.feed.post/date=2026-12-03/hour=22/
#   bash faza3_4/gzip_raw.sh                              ceo raw/
# Original se brise tek kad je raspakovan .json.gz iste velicine kao original.
set -euo pipefail

DRY=false
if [ "${1:-}" = "--dry-run" ]; then
    DRY=true
    shift
fi
PREFIX=${1:-raw/}
B=s3://bluesky
S3="aws s3 --profile minio"

# isti lock kao run_batch.sh: dok postoje i x.json i x.json.gz spark bi citao oba
LOCK=/tmp/bluesky_batch.lock
if ! $DRY; then
    if ! mkdir "$LOCK" 2>/dev/null; then
        echo "radi run_batch ili drugo pokretanje, probaj kasnije"
        exit 1
    fi
    trap 'rmdir "$LOCK"' EXIT
fi

# velicina i putanja svakog .json (ne .json.gz)
LIST=$($S3 ls "$B/$PREFIX" --recursive | awk '$4 ~ /\.json$/ {print $3, $4}')
if [ -z "$LIST" ]; then
    echo "nema .json fajlova u $PREFIX"
    exit 0
fi
echo "$(echo "$LIST" | wc -l | tr -d ' ') fajlova, $(echo "$LIST" | awk '{s+=$1} END{printf "%.1f", s/1048576}') MB"
$DRY && { echo "$LIST" | awk '{print $2}'; exit 0; }

n=0
before=0
after=0
while read -r size key; do
    src="$B/$key"
    dst="$B/$key.gz"

    # ako .gz vec postoji (prekinuto ranije) i dobar je, samo se brise original
    if ! { $S3 ls "$dst" >/dev/null 2>&1 && [ "$($S3 cp "$dst" - | gunzip | wc -c | tr -d ' ')" = "$size" ]; }; then
        $S3 cp "$src" - | gzip -6 | $S3 cp - "$dst"
        got=$($S3 cp "$dst" - | gunzip | wc -c | tr -d ' ')
        if [ "$got" != "$size" ]; then
            # los .gz se brise, original ostaje (inace bi spark citao oba)
            echo "GRESKA $key: original $size, raspakovano $got, ostavljam original"
            $S3 rm "$dst" >/dev/null
            continue
        fi
    fi
    gz=$($S3 ls "$dst" | awk '{print $3}')
    $S3 rm "$src" >/dev/null

    n=$((n + 1))
    before=$((before + size))
    after=$((after + gz))
    echo "$n $key $((size / 1024)) KB -> $((gz / 1024)) KB"
done <<<"$LIST"

echo "gotovo: $n fajlova, $((before / 1048576)) MB -> $((after / 1048576)) MB"
