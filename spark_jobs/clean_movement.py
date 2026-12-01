"""Clean Dominick's movement data for beer, cereal and soft drinks.

Keeps valid rows with sales, adds sales, gross profit, dates, promo and margin
flags, joins product details, and writes Parquet partitioned by category and year
Run: python spark_jobs/clean_movement.py
"""
from pyspark.sql import SparkSession, functions as F

RAW = "data/raw"
OUT = "data/clean/movement"
CATEGORIES = {"beer": "ber", "cereal": "cer", "soft_drinks": "sdr"}

spark = (
    SparkSession.builder
    .appName("clean_movement")
    .config("spark.driver.memory", "3g")
    .getOrCreate()
)
spark.sparkContext.setLogLevel("ERROR")

# 1.movement files and make it into one table 
frames = []
for category, code in CATEGORIES.items():
    df = (
        spark.read.csv(f"{RAW}/w{code}.csv", header=True, inferSchema=True)
        .withColumn("category", F.lit(category))
    )
    frames.append(df)
movement = frames[0].unionByName(frames[1]).unionByName(frames[2])

# 2.  product files
products = (
    spark.read.csv(
        [f"{RAW}/upc{code}.csv" for code in CATEGORIES.values()],
        header=True, inferSchema=True, encoding="ISO-8859-1",
    )
    .select("UPC", "DESCRIP", "SIZE", "NITEM")
    .dropDuplicates(["UPC"]) 
)

#  3. cleanups
clean = (
    movement
    .filter((F.col('OK') ==1) & (F.col("MOVE")>0))
    .withColumn("sales", F.col("PRICE") * F.col("MOVE") / F.col("QTY"))
    .withColumn("gross_profit", F.col("sales" * F.col("PROFIT") )/ 100)
    .withColumn("week_start", F.expr("date_add(date'1989-09-14', (WEEK - 1) * 7)"))
    .withColumn("year", F.year("week_start"))
    #B,C,S kepp as they are,  empty = none; anything else G, L = other
    .withColumn(
        "promo_code",
        F.when(F.col("SALE").isin("B", "C", "S"), F.col("SALE"))
         .when(F.col("SALE").isNull(), F.lit("none"))
         .otherwise(F.lit("other")),
    )
    .withColumn(
        "margin_group",
        F.when(F.col("PROFIT") < -50, "below -50%")
         .when(F.col("PROFIT") > 80 , "above 80%")
         .otherwise("normal"),
    )
    .join(products, on="UPC", how="left")
    .select(
        "category", "year", "week_start", "WEEK", "STORE", "UPC",
        "DESCRIP", "SIZE", "NITEM",
        "MOVE", "QTY", "PRICE", "sales", "PROFIT", "gross_profit",
        "promo_code", "margin_group",
    )
)

#  4.write parquet, one folder every category and year
clean.write.mode("overwrite").partitionBy("category", "year").parquet(OUT)
print("done")
spark.stop()