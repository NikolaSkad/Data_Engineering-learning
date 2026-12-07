#!/usr/bin/env bash
# Pokrece se u submit kontejneru:
#   docker compose exec submit bash /opt/app/submit.sh jobs/clean.py --date 2026-12-03
#   docker compose exec submit bash /opt/app/submit.sh pyspark   (interaktivno, za probu)
set -euo pipefail

JOB="${1:?navedi job (npr. jobs/clean.py) ili pyspark}"
shift # ostali argumenti idu jobu

# driver radi u ovom kontejneru, executori na workerima mu se javljaju preko ove adrese
DRIVER_HOST="$(hostname -i | awk '{print $1}')"

CONF=(
    --master spark://spark-master:7077
    --conf spark.driver.host="$DRIVER_HOST"
    --conf spark.log.level=WARN # bez INFO logova, samo upozorenja, greske i print

    # minio preko s3a (jar-ovi su vec u image-u, ne treba --packages)
    --conf spark.hadoop.fs.s3a.endpoint=http://minio:9000
    --conf spark.hadoop.fs.s3a.access.key="$MINIO_ROOT_USER"
    --conf spark.hadoop.fs.s3a.secret.key="$MINIO_ROOT_PASSWORD"
    --conf spark.hadoop.fs.s3a.path.style.access=true # minio:9000/bluesky, a ne bluesky.minio:9000
    --conf spark.hadoop.fs.s3a.connection.ssl.enabled=false # minio je na http

    # delta lake
    --conf spark.sql.extensions=io.delta.sql.DeltaSparkSessionExtension
    --conf spark.sql.catalog.spark_catalog=org.apache.spark.sql.delta.catalog.DeltaCatalog
)

if [ "$JOB" = "pyspark" ]; then
    exec /opt/spark/bin/pyspark "${CONF[@]}" "$@"
fi

exec /opt/spark/bin/spark-submit "${CONF[@]}" "/opt/app/$JOB" "$@"
