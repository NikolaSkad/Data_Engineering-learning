#!/bin/bash
# primer: bash run_job.sh IngestLogs "2010-12-01 08"
set -e # stop na prvoj gresci
cd "$(dirname "$0")" # radi iz bilo kog foldera

job=$1
shift # sklanja ime job-a, ostaju argumenti za job

# da ne pojede komande nalepljene iza ove
exec < /dev/null

# pravi jar od koda
(cd jobs && sbt package)

# pokrece job u spark kontejneru
docker compose exec -T spark /opt/spark/bin/spark-submit \
    --master "local[2]" \
    --class "jdp.$job" \
    /opt/jobs/target/scala-2.12/jdp-jobs_2.12-0.1.jar "$@"
