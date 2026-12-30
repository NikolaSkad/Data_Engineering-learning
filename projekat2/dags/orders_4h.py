import pendulum
from airflow.providers.docker.operators.docker import DockerOperator
from airflow.sdk import DAG
from airflow.timetables.interval import CronDataIntervalTimetable
from common import default_args, shop, spark

# pocetak grupe od 4 sata, npr 2010-12-01 08
BATCH = "{{ data_interval_start.strftime('%Y-%m-%d %H') }}"

with DAG(
    dag_id="orders_4h",
    default_args=default_args,
    # na 4 sata, obradjuje prethodna 4 sata
    schedule=CronDataIntervalTimetable("0 */4 * * *", timezone="UTC"),
    # prva grupa je 1.12. od 8h, poslednja 2.12. od 20h
    start_date=pendulum.datetime(2010, 12, 1, 8, tz="UTC"),
    end_date=pendulum.datetime(2010, 12, 2, 20, tz="UTC"),
    catchup=True,  # redom pokrece sve grupe od pocetka
    max_active_runs=1,  # jedna grupa u jednom trenutku
):
    generate_logs = DockerOperator(
        task_id="generate_logs",
        command=f"python3 /opt/shop/generator/generator.py --start '{BATCH}' --hours 4",
        **shop,
    )
    send_logs = DockerOperator(
        task_id="send_logs",
        command="bash /opt/shop/scripts/send_to_hdfs.sh logs",
        **shop,
    )
    ingest_logs = DockerOperator(
        task_id="ingest_logs",
        command=f"bash /opt/scripts/run_job.sh IngestLogs '{BATCH}'",
        **spark,
    )

    generate_logs >> send_logs >> ingest_logs
