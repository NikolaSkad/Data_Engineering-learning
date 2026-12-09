FROM apache/spark:4.2.0

USER root

# uv samo za instalaciju pythona
COPY --from=docker.io/astral/uv:0.13.13 /uv /bin/

# python 3.14 u /opt/python da ga vidi i korisnik spark, a ne u home od root-a
ENV UV_PYTHON_INSTALL_DIR=/opt/python
ENV UV_PYTHON_BIN_DIR=/usr/local/bin
RUN uv python install 3.14

# psycopg za DELETE u postgres pre upisa
RUN uv pip install --python /usr/local/bin/python3.14 --system --break-system-packages "psycopg[binary]==3.3.10"

# driver i executori koriste isti python
ENV PYSPARK_PYTHON=/usr/local/bin/python3.14

# jar-ovi u /opt/spark/jars, spark ih ucita sam (bez --packages)
ARG MAVEN=https://repo1.maven.org/maven2

# s3a za minio, ista verzija kao hadoop u image-u (3.5.0)
ADD --chmod=644 ${MAVEN}/org/apache/hadoop/hadoop-aws/3.5.0/hadoop-aws-3.5.0.jar /opt/spark/jars/
ADD --chmod=644 ${MAVEN}/software/amazon/awssdk/bundle/2.35.4/bundle-2.35.4.jar /opt/spark/jars/
ADD --chmod=644 ${MAVEN}/software/amazon/s3/analyticsaccelerator/analyticsaccelerator-s3/1.3.1/analyticsaccelerator-s3-1.3.1.jar /opt/spark/jars/

# delta lake za spark 4.2
ADD --chmod=644 ${MAVEN}/io/delta/delta-spark_4.2_2.13/4.4.1/delta-spark_4.2_2.13-4.4.1.jar /opt/spark/jars/
ADD --chmod=644 ${MAVEN}/io/delta/delta-storage/4.4.1/delta-storage-4.4.1.jar /opt/spark/jars/

# postgres jdbc
ADD --chmod=644 ${MAVEN}/org/postgresql/postgresql/42.7.15/postgresql-42.7.15.jar /opt/spark/jars/

# kafka za streaming (faza 4)
ADD --chmod=644 ${MAVEN}/org/apache/spark/spark-sql-kafka-0-10_2.13/4.2.0/spark-sql-kafka-0-10_2.13-4.2.0.jar /opt/spark/jars/
ADD --chmod=644 ${MAVEN}/org/apache/spark/spark-token-provider-kafka-0-10_2.13/4.2.0/spark-token-provider-kafka-0-10_2.13-4.2.0.jar /opt/spark/jars/
ADD --chmod=644 ${MAVEN}/org/apache/kafka/kafka-clients/3.9.2/kafka-clients-3.9.2.jar /opt/spark/jars/
ADD --chmod=644 ${MAVEN}/org/apache/commons/commons-pool2/2.13.1/commons-pool2-2.13.1.jar /opt/spark/jars/

USER spark
