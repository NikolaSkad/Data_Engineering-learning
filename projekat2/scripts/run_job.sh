#!/bin/bash
# pokrece spark job, npr: run_job.sh IngestLogs "2010-12-01 08"
set -eo pipefail # stop na gresci, i kad pukne spark-submit ispred tee

job=$1
arg=$2
# npr IngestLogs_2010-12-01_08.log
log="/opt/logs/${job}_${arg// /_}.log"

# ispis ide u konzolu i u log fajl
/opt/spark/bin/spark-submit \
    --master "local[2]" \
    --class "jdp.$job" \
    /opt/jobs/target/scala-2.12/jdp-jobs_2.12-0.1.jar "$arg" 2>&1 | tee "$log"
