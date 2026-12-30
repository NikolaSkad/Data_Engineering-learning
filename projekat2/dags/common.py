import os
from datetime import timedelta
from typing import Any

from airflow.providers.smtp.notifications.smtp import SmtpNotifier
from docker.types import Mount

# folder projekta na mac-u
PROJECT = os.environ["PROJECT_HOST"]

# mejl kad task padne, kaze koji task i za koji datum
failure_email = SmtpNotifier(
    from_email="airflow@jdp.local",
    to="admin@jdp.local",
    subject="Job failed: {{ ti.dag_id }}.{{ ti.task_id }}",
    html_content="""
        <p>DAG: {{ ti.dag_id }}</p>
        <p>Task: {{ ti.task_id }}</p>
        <p>Date: {{ logical_date }}</p>
        <p>Error: {{ exception }}</p>
        <p><a href="{{ ti.log_url }}">Open log</a></p>
    """,
)

# vazi za sve taskove
default_args: dict[str, Any] = {
    "owner": "nikola",
    "retries": 1,  # kad task padne, proba jos jednom
    "retry_delay": timedelta(minutes=1),
    "execution_timeout": timedelta(minutes=10),
    "on_failure_callback": failure_email,  # tek kad padne i drugi pokusaj
}


# povezuje folder sa mac-a sa folderom u kontejneru
def mount(source, target, read_only=True):
    return Mount(
        source=f"{PROJECT}/{source}", target=target, type="bind", read_only=read_only
    )


# kontejner prodavnice, pravi fajlove i salje ih na hdfs
shop: dict[str, Any] = {
    "image": "apache/hadoop:3.4.3",
    "user": "root",
    "environment": {
        "CORE-SITE.XML_fs.defaultFS": "hdfs://namenode:8020",
        "HDFS-SITE.XML_dfs.replication": "2",
        "HADOOP_HEAPSIZE_MAX": "512m",
    },
    "mounts": [
        mount("generator", "/opt/shop/generator"),
        mount("scripts", "/opt/shop/scripts"),
        mount("data", "/opt/shop/data", read_only=False),
    ],
    "network_mode": "projekat2_default",
    "auto_remove": "success",
    "mount_tmp_dir": False,
}

# kontejner za spark job-ove
spark: dict[str, Any] = {
    "image": "apache/spark:3.5.3-scala2.12-java17-ubuntu",
    "environment": {"HADOOP_USER_NAME": "root"},
    "mounts": [
        mount("jobs", "/opt/jobs"),
        mount("scripts", "/opt/scripts"),
        mount("logs", "/opt/logs", read_only=False),
        mount("spark/spark-defaults.conf", "/opt/spark/conf/spark-defaults.conf"),
    ],
    "network_mode": "projekat2_default",
    "auto_remove": "success",
    "mount_tmp_dir": False,
}
