import os
from datetime import timedelta
from typing import Any

import pendulum
from airflow.providers.docker.operators.docker import DockerOperator
from airflow.sdk import DAG
from airflow.timetables.trigger import CronTriggerTimetable
from docker.types import Mount

# vazi za sve taskove
default_args = {
    "owner": "nikola",
    "retries": 2,  # kad task padne, ponovi ga jos 2 puta
    "retry_delay": timedelta(minutes=5),  # cekaj 5 min izmedju pokusaja
    "execution_timeout": timedelta(
        minutes=10
    ),  # ako zaglavi prekini ga, ceo DAG je gotov za 2-3min max
}

# isto za oba taska
docker_defaults: dict[str, Any] = {
    "image": "bluesky-spark:latest",
    "private_environment": {
        "MINIO_ROOT_USER": os.environ["MINIO_ROOT_USER"],
        "MINIO_ROOT_PASSWORD": os.environ["MINIO_ROOT_PASSWORD"],
        "POSTGRES_DB": os.environ["POSTGRES_DB"],
        "POSTGRES_USER": os.environ["POSTGRES_USER"],
        "POSTGRES_PASSWORD": os.environ["POSTGRES_PASSWORD"],
    },
    "mounts": [
        Mount(
            source=os.environ["FAZA3_HOST"],
            target="/opt/app",
            type="bind",
            read_only=True,
        )
    ],
    "network_mode": "projekat1_bluesky",
    "auto_remove": "success",
    "mount_tmp_dir": False,
}

dag = DAG(
    default_args=default_args,
    dag_id="bluesky_batch",
    # svaki sat u n:15 obradjuje prethodni sat
    # bez interval bi u 17:15 obradio sat 17, a ne 16
    schedule=CronTriggerTimetable(
        "15 * * * *", timezone="UTC", interval=timedelta(hours=1)
    ),
    start_date=pendulum.datetime(
        2026, 12, 9, tz="UTC"
    ),  # od kad dag vazi, bez catchup ne pokrece stare sate
    catchup=False,  # ne pokrece propustene sate
    max_active_runs=1,  # ne pokrece novo dok pokrenut DAG ne zavrsi
)

clean = DockerOperator(
    task_id="clean",
    command=(
        "bash /opt/app/submit.sh jobs/clean.py"
        " --date {{ data_interval_start.strftime('%Y-%m-%d') }}"
        " --hour {{ data_interval_start.hour }}"
    ),
    **docker_defaults,
    dag=dag,
)
aggregate = DockerOperator(
    task_id="aggregate",
    command=(
        "bash /opt/app/submit.sh jobs/aggregate.py"
        " --date {{ data_interval_start.strftime('%Y-%m-%d') }}"
    ),
    **docker_defaults,
    dag=dag,
)

# prvo raw json iz minio za taj sat bez duplikata u deltu
# zatim delta za ceo dan, obrada i upis u DB
clean >> aggregate
