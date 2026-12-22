resource "aws_athena_workgroup" "optical" {
  name = local.athena_workgroup
  tags = local.tags

  configuration {
    enforce_workgroup_configuration    = true
    publish_cloudwatch_metrics_enabled = true
    bytes_scanned_cutoff_per_query     = var.athena_bytes_scanned_cutoff

    result_configuration {
      output_location = "s3://${aws_s3_bucket.athena_results.bucket}/queries/"

      encryption_configuration {
        encryption_option = "SSE_S3"
      }
    }
  }
}

resource "aws_athena_named_query" "wafer_yield_by_lot" {
  name      = "${local.name_prefix}-wafer-yield-by-lot"
  workgroup = aws_athena_workgroup.optical.id
  database  = aws_glue_catalog_database.optical.name
  query     = <<-SQL
    SELECT
      wafer_lot,
      COUNT(*) AS die_count,
      SUM(CASE WHEN pass_fail = 'PASS' THEN 1 ELSE 0 END) AS pass_count,
      SUM(CASE WHEN pass_fail = 'FAIL' THEN 1 ELSE 0 END) AS fail_count,
      ROUND(
        100.0 * SUM(CASE WHEN pass_fail = 'PASS' THEN 1 ELSE 0 END) / COUNT(*),
        2
      ) AS yield_pct
    FROM ${aws_glue_catalog_database.optical.name}.${aws_glue_catalog_table.optical_tests.name}
    -- wafer_lot is required because projection.wafer_lot.type is injected (D-005).
    -- Change LOT-001 to the lot you want to scan.
    WHERE wafer_lot = 'LOT-001'
    GROUP BY wafer_lot
    ORDER BY wafer_lot
  SQL
}

resource "aws_athena_named_query" "defect_summary" {
  name      = "${local.name_prefix}-defect-summary"
  workgroup = aws_athena_workgroup.optical.id
  database  = aws_glue_catalog_database.optical.name
  query     = <<-SQL
    SELECT
      wafer_lot,
      defect_class,
      COUNT(*) AS defect_count
    FROM ${aws_glue_catalog_database.optical.name}.${aws_glue_catalog_table.optical_tests.name}
    -- wafer_lot is required because projection.wafer_lot.type is injected (D-005).
    -- Change LOT-001 to the lot you want to scan.
    WHERE wafer_lot = 'LOT-001'
      AND pass_fail = 'FAIL'
    GROUP BY wafer_lot, defect_class
    ORDER BY wafer_lot, defect_count DESC, defect_class
  SQL
}

resource "aws_athena_named_query" "insertion_loss_outliers" {
  name      = "${local.name_prefix}-insertion-loss-outliers"
  workgroup = aws_athena_workgroup.optical.id
  database  = aws_glue_catalog_database.optical.name
  query     = <<-SQL
    SELECT
      wafer_lot,
      wafer_id,
      die_x,
      die_y,
      insertion_loss_db,
      return_loss_db,
      wavelength_nm,
      pass_fail,
      defect_class,
      measured_at,
      test_date
    FROM ${aws_glue_catalog_database.optical.name}.${aws_glue_catalog_table.optical_tests.name}
    -- wafer_lot is required because projection.wafer_lot.type is injected (D-005).
    -- Change LOT-001 to the lot you want to scan.
    WHERE wafer_lot = 'LOT-001'
      AND insertion_loss_db > 3.0
    ORDER BY insertion_loss_db DESC, wafer_lot, wafer_id, die_x, die_y
  SQL
}
