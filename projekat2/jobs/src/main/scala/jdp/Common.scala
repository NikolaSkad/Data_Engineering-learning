package jdp

import org.apache.spark.sql.SparkSession

// zajednicko za sve job-ove
object Common {
  // pravi spark sesiju povezanu sa hive-om
  def createSpark(appName: String): SparkSession = {
    val spark = SparkSession
      .builder()
      .appName(appName)
      // prepisuje samo particije koje upisuje, ne celu tabelu
      .config("spark.sql.sources.partitionOverwriteMode", "dynamic")
      .enableHiveSupport()
      .getOrCreate()

    // prikazuje samo upozorenja i greske
    spark.sparkContext.setLogLevel("WARN")
    spark
  }
}
