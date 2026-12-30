package jdp

import java.sql.Date
import java.time.LocalDate

// red faza: jednom dnevno upisuje cene proizvoda za taj dan u hive tabelu product_info
object UpdateProducts {
  // kolone u fajlu, redom
  private val fileSchema =
    "stock_code STRING, description STRING, unit_price DECIMAL(10,3), price_date DATE"

  // upisuje cene za jedan dan, dan dobija kao argument
  def main(args: Array[String]): Unit = {
    require(args.length == 1, "usage: UpdateProducts 2010-12-01")
    val day = LocalDate.parse(args(0))

    val spark = Common.createSpark("update-products")
    import spark.implicits._

    // ako fajl ne postoji, job pada
    val rows = spark.read
      .schema(fileSchema)
      // navodnik u opisu je dupliran, npr "FRAME 7"" SIZE"
      .option("escape", "\"")
      .csv(s"/raw/products/$day.txt")

    // izbacuje redove bez sifre ili cene i one sa pogresnim datumom
    val products = rows
      .filter($"stock_code".isNotNull && $"unit_price".isNotNull)
      .filter($"price_date" === Date.valueOf(day))

    val total = rows.count()
    val good = products.count()
    println(s"valid rows: $good, skipped: ${total - good}")

    // pravi tabelu ako ne postoji
    spark.sql("""
      CREATE TABLE IF NOT EXISTS product_info (
        stock_code STRING,
        description STRING,
        unit_price DECIMAL(10,3),
        price_date DATE
      )
      USING PARQUET
      PARTITIONED BY (price_date)
    """)

    // prepisuje samo cene za taj dan
    products.coalesce(1).write.mode("overwrite").insertInto("product_info")

    spark.stop()
  }
}
