// spark 3.5 je build-ovan za scala 2.12
ThisBuild / scalaVersion := "2.12.18"

lazy val root = (project in file("."))
  .settings(
    name := "jdp-jobs",
    version := "0.1",
    libraryDependencies ++= Seq(
      // provided jer spark vec postoji na klasteru, ne pakujem ga u jar
      "org.apache.spark" %% "spark-sql" % "3.5.3" % "provided",
      "org.apache.spark" %% "spark-hive" % "3.5.3" % "provided",
      "org.postgresql" % "postgresql" % "42.7.4"
    )
  )
