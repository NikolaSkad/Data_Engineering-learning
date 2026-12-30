import pendulum
from airflow.providers.docker.operators.docker import DockerOperator
from airflow.sdk import DAG
from airflow.timetables.trigger import CronTriggerTimetable
from common import default_args, shop, spark

# dan koji se obradjuje, npr 2010-12-01
DAY = "{{ ds }}"

with DAG(
    dag_id="daily_updates",
    default_args=default_args,
    # u ponoc, pre prve grupe kupovina tog dana
    schedule=CronTriggerTimetable("0 0 * * *", timezone="UTC"),
    start_date=pendulum.datetime(2010, 12, 1, tz="UTC"),
    end_date=pendulum.datetime(2010, 12, 2, tz="UTC"),
    catchup=True,  # redom pokrece sve dane od pocetka
    max_active_runs=1,  # jedan dan u jednom trenutku
):
    generate_daily = DockerOperator(
        task_id="generate_daily",
        command=f"python3 /opt/shop/generator/generator.py --day {DAY}",
        **shop,
    )
    send_daily = DockerOperator(
        task_id="send_daily",
        command="bash /opt/shop/scripts/send_to_hdfs.sh countries products",
        **shop,
    )
    update_countries = DockerOperator(
        task_id="update_countries",
        command=f"bash /opt/scripts/run_job.sh UpdateCountries {DAY}",
        **spark,
    )
    update_products = DockerOperator(
        task_id="update_products",
        command=f"bash /opt/scripts/run_job.sh UpdateProducts {DAY}",
        **spark,
    )

    generate_daily >> send_daily >> [update_countries, update_products]
