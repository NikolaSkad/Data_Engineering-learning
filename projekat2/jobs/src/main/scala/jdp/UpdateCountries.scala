package jdp

import java.time.LocalDate

// jedan red iz fajla sa zemljama
case class Country(countryId: String, countryName: String)

// red faza: jednom dnevno dodaje nove zemlje u hive tabelu country
object UpdateCountries {
  // od reda "1001,United Kingdom" pravi Country, a None ako red nije ispravan
  def parseLine(line: String): Option[Country] =
    line.split(",", 2) match {
      case Array(id, name) if id.nonEmpty && name.nonEmpty => Some(Country(id, name))
      case _                                               => None
    }

  // dodaje zemlje iz jednog dana, dan dobija kao argument
  def main(args: Array[String]): Unit = {
    require(args.length == 1, "usage: UpdateCountries 2010-12-01")
    val day = LocalDate.parse(args(0))

    val spark = Common.createSpark("update-countries")
    import spark.implicits._

    // ako fajl ne postoji, job pada
    val lines = spark.sparkContext.textFile(s"/raw/countries/$day.txt")
    val countries = lines.flatMap(line => parseLine(line)).toDF()

    // pravi tabelu ako ne postoji
    spark.sql("""
      CREATE TABLE IF NOT EXISTS country (
        country_id STRING,
        country_name STRING
      )
      USING PARQUET
    """)

    // ostavlja samo zemlje kojih jos nema u tabeli
    val existing = spark.table("country")
    val newCountries = countries
      .join(existing, countries("countryId") === existing("country_id"), "left_anti")
      .cache()

    val total = lines.count()
    val added = newCountries.count()
    println(s"rows: $total, skipped: ${total - countries.count()}, added: $added")

    // upisuje samo ako ima novih
    if (added > 0) {
      newCountries.coalesce(1).write.mode("append").insertInto("country")
    }

    spark.stop()
  }
}
