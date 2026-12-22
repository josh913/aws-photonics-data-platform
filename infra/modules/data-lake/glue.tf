resource "aws_glue_catalog_database" "optical" {
  name        = local.glue_database_name
  description = "Photonics optical-test catalog for ${var.environment}."
}

# Partition projection avoids a crawler and keeps Athena scans bounded (D-005).
resource "aws_glue_catalog_table" "optical_tests" {
  name          = local.glue_table_name
  database_name = aws_glue_catalog_database.optical.name
  table_type    = "EXTERNAL_TABLE"

  parameters = {
    EXTERNAL                             = "TRUE"
    "classification"                     = "parquet"
    "parquet.compression"                = "SNAPPY"
    "projection.enabled"                 = "true"
    "projection.test_date.type"          = "date"
    "projection.test_date.format"        = "yyyy-MM-dd"
    "projection.test_date.range"         = "2024-01-01,NOW"
    "projection.test_date.interval"      = "1"
    "projection.test_date.interval.unit" = "DAYS"
    "projection.wafer_lot.type"          = "injected"
    "storage.location.template"          = "s3://${aws_s3_bucket.curated.bucket}/curated/optical_tests/test_date=$${test_date}/wafer_lot=$${wafer_lot}/"
  }

  storage_descriptor {
    location      = "s3://${aws_s3_bucket.curated.bucket}/curated/optical_tests/"
    input_format  = "org.apache.hadoop.hive.ql.io.parquet.MapredParquetInputFormat"
    output_format = "org.apache.hadoop.hive.ql.io.parquet.MapredParquetOutputFormat"

    ser_de_info {
      name                  = "optical-tests-parquet"
      serialization_library = "org.apache.hadoop.hive.ql.io.parquet.serde.ParquetHiveSerDe"
      parameters = {
        "serialization.format" = "1"
      }
    }

    columns {
      name = "wafer_id"
      type = "string"
    }
    columns {
      name = "die_x"
      type = "int"
    }
    columns {
      name = "die_y"
      type = "int"
    }
    columns {
      name = "insertion_loss_db"
      type = "double"
    }
    columns {
      name = "return_loss_db"
      type = "double"
    }
    columns {
      name = "wavelength_nm"
      type = "double"
    }
    columns {
      name = "pass_fail"
      type = "string"
    }
    columns {
      name = "defect_class"
      type = "string"
    }
    columns {
      name = "measured_at"
      type = "string"
    }
  }

  partition_keys {
    name = "test_date"
    type = "string"
  }
  partition_keys {
    name = "wafer_lot"
    type = "string"
  }
}

data "archive_file" "etl_package" {
  type        = "zip"
  source_dir  = "${path.module}/../../../src"
  output_path = "${path.module}/.build/photonics_platform.zip"
  excludes    = ["**/__pycache__", "**/*.pyc"]
}

resource "aws_s3_object" "glue_script" {
  bucket       = aws_s3_bucket.raw.id
  key          = local.glue_script_key
  source       = "${path.module}/../../../src/photonics_platform/etl/glue_job.py"
  etag         = filemd5("${path.module}/../../../src/photonics_platform/etl/glue_job.py")
  content_type = "text/x-python"
  tags         = local.tags
}

resource "aws_s3_object" "glue_package" {
  bucket       = aws_s3_bucket.raw.id
  key          = local.glue_package_key
  source       = data.archive_file.etl_package.output_path
  etag         = data.archive_file.etl_package.output_md5
  content_type = "application/zip"
  tags         = local.tags
}

resource "aws_glue_job" "optical_etl" {
  name         = local.glue_job_name
  role_arn     = aws_iam_role.glue_etl.arn
  max_capacity = 0.0625
  timeout      = 30
  tags         = local.tags

  command {
    name            = "pythonshell"
    python_version  = "3.9"
    script_location = "s3://${aws_s3_bucket.raw.bucket}/${aws_s3_object.glue_script.key}"
  }

  default_arguments = {
    "--job-language"                     = "python"
    "--extra-py-files"                   = "s3://${aws_s3_bucket.raw.bucket}/${aws_s3_object.glue_package.key}"
    "--additional-python-modules"        = "pyarrow==15.0.2"
    "--RAW_URI"                          = "s3://${aws_s3_bucket.raw.bucket}"
    "--CURATED_URI"                      = "s3://${aws_s3_bucket.curated.bucket}"
    "--QUARANTINE_URI"                   = "s3://${aws_s3_bucket.raw.bucket}"
    "--enable-metrics"                   = "true"
    "--enable-continuous-cloudwatch-log" = "true"
  }

  depends_on = [aws_iam_role_policy.glue_etl]
}

# D-007: scheduled ETL stays off in dev/test. Prod sets enable_scheduled_etl.
resource "aws_glue_trigger" "scheduled_etl" {
  count    = var.enable_scheduled_etl ? 1 : 0
  name     = "${local.name_prefix}-optical-etl-schedule"
  type     = "SCHEDULED"
  schedule = var.etl_schedule_cron
  enabled  = true
  tags     = local.tags

  actions {
    job_name = aws_glue_job.optical_etl.name
  }
}
