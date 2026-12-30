package jdp

import java.sql.Timestamp
import java.time.LocalDateTime
import java.time.format.DateTimeFormatter
import org.apache.spark.sql.SparkSession
import scala.util.Try
import org.apache.spark.sql.functions.{floor, hour, to_date}

// jedan red iz loga, svi id-jevi su tekst jer imaju i slova
case class Order(
    invoiceNo: String,
    stockCode: String,
    quantity: Int,
    invoiceDate: Timestamp,
    customerId: String,
    countryId: String,
    region: Int
)

// red faza: na svaka 4h pokupi nove logove sa hdfs i upise u hive main tabelu
object IngestLogs {
  // oblik datuma u logu
  private val dateFormat = DateTimeFormatter.ofPattern("MM/dd/yyyy HH:mm")
  // oblik pocetka grupe, npr 2010-12-01 08
  private val batchFormat = DateTimeFormatter.ofPattern("yyyy-MM-dd HH")
  // oblik imena log fajla, npr 2010-12-01_08
  private val fileFormat = DateTimeFormatter.ofPattern("yyyy-MM-dd_HH")

  // od jednog reda teksta pravi Order, a None ako red nije ispravan
  def parseLine(line: String): Option[Order] = Try {
    val fields = line.split(",", -1)
    require(fields.length == 6)

    // prazan kupac postaje null
    val customerId = if (fields(4).isEmpty) null else fields(4)
    // 1001-5 deli na kod zemlje i region
    val country = fields(5).split("-")

    Order(
      invoiceNo = fields(0),
      stockCode = fields(1),
      quantity = fields(2).toInt,
      invoiceDate = Timestamp.valueOf(LocalDateTime.parse(fields(3), dateFormat)),
      customerId = customerId,
      countryId = country(0),
      region = country(1).toInt
    )
  }.toOption

  // vraca putanje 4 log fajla, za svaki sat u grupi po jedan
  def logPaths(batchStart: LocalDateTime): Seq[String] =
    (0 until 4).map(i => s"/raw/logs/${batchStart.plusHours(i).format(fileFormat)}.log")

  // upisuje jednu grupu od 4 sata, pocetak grupe dobija kao argument
  def main(args: Array[String]): Unit = {
    require(args.length == 1, "usage: IngestLogs \"2010-12-01 08\"")
    val batchStart = LocalDateTime.parse(args(0), batchFormat)
    // grupa mora da krene u 0, 4, 8, 12, 16 ili 20h, inace bi prepisala pola tudje
    require(batchStart.getHour % 4 == 0, "batch must start at 00, 04, 08, 12, 16 or 20")

    val spark = SparkSession
      .builder()
      .appName("ingest-logs")
      .config("spark.sql.sources.partitionOverwriteMode", "dynamic")
      .enableHiveSupport()
      .getOrCreate()
    import spark.implicits._

    spark.sparkContext.setLogLevel("WARN")

    // ako neki fajl ne postoji, job pada
    val lines = spark.sparkContext.textFile(logPaths(batchStart).mkString(","))

    val orders = lines.flatMap(line => parseLine(line)).toDF()

    // koliko redova nije moglo da se procita
    val total = lines.count()
    val good = orders.count()
    println(s"valid rows: $good, skipped: ${total - good}")

    // pravi tabelu ako ne postoji
    spark.sql("""
      CREATE TABLE IF NOT EXISTS orders (
        invoice_no STRING,
        stock_code STRING,
        quantity INT,
        invoice_date TIMESTAMP,
        customer_id STRING,
        country_id STRING,
        region INT,
        order_date DATE,
        batch_hour INT
      )
      USING PARQUET
      PARTITIONED BY (order_date, batch_hour)
    """)

    // dodaje dan i pocetak grupe od 4 sata, pa upisuje u tabelu
    orders
      .withColumn("order_date", to_date($"invoiceDate"))
      .withColumn("batch_hour", (floor(hour($"invoiceDate") / 4) * 4).cast("int"))
      .coalesce(1)
      .write
      .mode("overwrite")
      .insertInto("orders")

    spark.stop()
  }
}
