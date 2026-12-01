#!/usr/bin/env bash
# Upload cleaned Parquet to Cloud Storage and load it into BigQuery.
# Run after: python spark_jobs/clean_movement.py
set -e
PROJECT="friends-meetup-795007"
BUCKET="gs://${PROJECT}-retail"
SRC="${BUCKET}/clean/movement"

# replace the old copy in the bucket, so deleted files don't linger
gcloud storage rm -r "${SRC}" 2>/dev/null || true
gcloud storage cp -r data/clean/movement "${BUCKET}/clean/"

bq load \
  --source_format=PARQUET \
  --hive_partitioning_mode=AUTO \
  --hive_partitioning_source_uri_prefix="${SRC}/" \
  --time_partitioning_field=week_start \
  --time_partitioning_type=MONTH \
  --clustering_fields=category,STORE \
  --replace \
  retail.movement_clean \
  "${SRC}/*.parquet"

# reconcile: should match check 10
bq query --use_legacy_sql=false \
  'select category, count(*) as n_rows, round(sum(sales), 0) as sales
   from retail.movement_clean group by category order by category'
