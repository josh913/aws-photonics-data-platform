# D-013: pipeline definitions are $0/mo. Executions are operator- or
# event-triggered and stay dry-run in dev/test because live compute is off.

locals {
  tabular_pipeline_definition = jsonencode({
    Version = "2020-12-01"
    Metadata = {
      PhotonicsWorkload    = "tabular"
      PhotonicsEnvironment = var.environment
      PhotonicsDecision    = "D-013"
    }
    Parameters = [
      { Name = "ProcessingInstanceType", Type = "String", DefaultValue = "ml.m5.xlarge" },
      { Name = "TrainingInstanceType", Type = "String", DefaultValue = "ml.m5.xlarge" },
      { Name = "InputDataUrl", Type = "String", DefaultValue = "s3://${var.curated_bucket_name}/curated/optical_tests/" },
      { Name = "MetricThreshold", Type = "Float", DefaultValue = 0.70 },
      { Name = "ModelApprovalStatus", Type = "String", DefaultValue = "PendingManualApproval" },
    ]
    Steps = [
      {
        Name = "Preprocess"
        Type = "Processing"
        Arguments = {
          ProcessingResources = {
            ClusterConfig = {
              InstanceType   = { "Get" = "Parameters.ProcessingInstanceType" }
              InstanceCount  = 1
              VolumeSizeInGB = 30
            }
          }
          AppSpecification = {
            ImageUri            = local.sklearn_image
            ContainerEntrypoint = ["python3", "/opt/ml/processing/code/preprocess.py"]
            ContainerArguments  = ["--workload", "tabular"]
          }
          RoleArn = aws_iam_role.sagemaker_exec.arn
          ProcessingInputs = [
            {
              InputName  = "input"
              AppManaged = false
              S3Input = {
                S3Uri       = { "Get" = "Parameters.InputDataUrl" }
                LocalPath   = "/opt/ml/processing/input"
                S3DataType  = "S3Prefix"
                S3InputMode = "File"
              }
            }
          ]
          ProcessingOutputConfig = {
            Outputs = [
              {
                OutputName = "processed"
                S3Output = {
                  S3Uri        = "s3://${var.artifacts_bucket_name}/ml/tabular/processed/"
                  LocalPath    = "/opt/ml/processing/output"
                  S3UploadMode = "EndOfJob"
                }
              }
            ]
          }
        }
      },
      {
        Name      = "Train"
        Type      = "Training"
        DependsOn = ["Preprocess"]
        Arguments = {
          AlgorithmSpecification = {
            TrainingImage     = local.sklearn_image
            TrainingInputMode = "File"
          }
          HyperParameters = {
            objective   = "binary:logistic"
            eval_metric = "auc"
            features    = "insertion_loss_db,return_loss_db,wavelength_nm,lot_yield"
          }
          RoleArn = aws_iam_role.sagemaker_exec.arn
          InputDataConfig = [
            {
              ChannelName = "train"
              DataSource = {
                S3DataSource = {
                  S3DataType             = "S3Prefix"
                  S3Uri                  = "s3://${var.artifacts_bucket_name}/ml/tabular/processed/"
                  S3DataDistributionType = "FullyReplicated"
                }
              }
              ContentType = "text/csv"
            }
          ]
          OutputDataConfig = {
            S3OutputPath = "s3://${var.artifacts_bucket_name}/ml/tabular/models/"
          }
          ResourceConfig = {
            InstanceType   = { "Get" = "Parameters.TrainingInstanceType" }
            InstanceCount  = 1
            VolumeSizeInGB = 30
          }
          StoppingCondition = { MaxRuntimeInSeconds = 3600 }
        }
      },
      {
        Name      = "Evaluate"
        Type      = "Processing"
        DependsOn = ["Train"]
        Arguments = {
          ProcessingResources = {
            ClusterConfig = {
              InstanceType   = { "Get" = "Parameters.ProcessingInstanceType" }
              InstanceCount  = 1
              VolumeSizeInGB = 30
            }
          }
          AppSpecification = {
            ImageUri            = local.sklearn_image
            ContainerEntrypoint = ["python3", "/opt/ml/processing/code/evaluate.py"]
            ContainerArguments  = ["--workload", "tabular", "--metric", "f1"]
          }
          RoleArn = aws_iam_role.sagemaker_exec.arn
          ProcessingInputs = [
            {
              InputName  = "input"
              AppManaged = false
              S3Input = {
                S3Uri       = "s3://${var.artifacts_bucket_name}/ml/tabular/processed/"
                LocalPath   = "/opt/ml/processing/input"
                S3DataType  = "S3Prefix"
                S3InputMode = "File"
              }
            },
            {
              InputName  = "model"
              AppManaged = false
              S3Input = {
                S3Uri       = { "Get" = "Steps.Train.ModelArtifacts.S3ModelArtifacts" }
                LocalPath   = "/opt/ml/processing/model"
                S3DataType  = "S3Prefix"
                S3InputMode = "File"
              }
            }
          ]
          ProcessingOutputConfig = {
            Outputs = [
              {
                OutputName = "evaluation"
                S3Output = {
                  S3Uri        = "s3://${var.artifacts_bucket_name}/ml/tabular/evaluation/"
                  LocalPath    = "/opt/ml/processing/output"
                  S3UploadMode = "EndOfJob"
                }
              }
            ]
          }
        }
        # D-013: PropertyFiles is a Processing step field, not a CreateProcessingJob argument.
        PropertyFiles = [
          {
            PropertyFileName = "EvaluationReport"
            OutputName       = "evaluation"
            FilePath         = "evaluation.json"
          }
        ]
      },
      {
        Name      = "ConditionalRegister"
        Type      = "Condition"
        DependsOn = ["Evaluate"]
        Arguments = {
          Conditions = [
            {
              Type = "GreaterThanOrEqualTo"
              LeftValue = {
                "Std:JsonGet" = {
                  Path = "metrics.f1.value"
                  PropertyFile = {
                    "Get" = "Steps.Evaluate.PropertyFiles.EvaluationReport"
                  }
                }
              }
              RightValue = { "Get" = "Parameters.MetricThreshold" }
            }
          ]
          IfSteps = [
            {
              Name = "RegisterModel"
              Type = "RegisterModel"
              Arguments = {
                ModelPackageGroupName = aws_sagemaker_model_package_group.defect_models.model_package_group_name
                ModelApprovalStatus   = { "Get" = "Parameters.ModelApprovalStatus" }
                InferenceSpecification = {
                  Containers = [
                    {
                      Image        = local.sklearn_image
                      ModelDataUrl = { "Get" = "Steps.Train.ModelArtifacts.S3ModelArtifacts" }
                    }
                  ]
                  SupportedContentTypes      = ["application/json", "text/csv"]
                  SupportedResponseMIMETypes = ["application/json"]
                }
              }
            }
          ]
          ElseSteps = []
        }
      }
    ]
  })

  cv_pipeline_definition = jsonencode({
    Version = "2020-12-01"
    Metadata = {
      PhotonicsWorkload    = "cv"
      PhotonicsEnvironment = var.environment
      PhotonicsDecision    = "D-013"
    }
    Parameters = [
      { Name = "ProcessingInstanceType", Type = "String", DefaultValue = "ml.m5.xlarge" },
      { Name = "TrainingInstanceType", Type = "String", DefaultValue = "ml.m5.xlarge" },
      { Name = "InputDataUrl", Type = "String", DefaultValue = "s3://${var.artifacts_bucket_name}/ml/cv/images/" },
      { Name = "MetricThreshold", Type = "Float", DefaultValue = 0.75 },
      { Name = "ModelApprovalStatus", Type = "String", DefaultValue = "PendingManualApproval" },
    ]
    Steps = [
      {
        Name = "Preprocess"
        Type = "Processing"
        Arguments = {
          ProcessingResources = {
            ClusterConfig = {
              InstanceType   = { "Get" = "Parameters.ProcessingInstanceType" }
              InstanceCount  = 1
              VolumeSizeInGB = 30
            }
          }
          AppSpecification = {
            ImageUri            = local.sklearn_image
            ContainerEntrypoint = ["python3", "/opt/ml/processing/code/preprocess.py"]
            ContainerArguments  = ["--workload", "cv"]
          }
          RoleArn = aws_iam_role.sagemaker_exec.arn
          ProcessingInputs = [
            {
              InputName  = "input"
              AppManaged = false
              S3Input = {
                S3Uri       = { "Get" = "Parameters.InputDataUrl" }
                LocalPath   = "/opt/ml/processing/input"
                S3DataType  = "S3Prefix"
                S3InputMode = "File"
              }
            }
          ]
          ProcessingOutputConfig = {
            Outputs = [
              {
                OutputName = "processed"
                S3Output = {
                  S3Uri        = "s3://${var.artifacts_bucket_name}/ml/cv/processed/"
                  LocalPath    = "/opt/ml/processing/output"
                  S3UploadMode = "EndOfJob"
                }
              }
            ]
          }
        }
      },
      {
        Name      = "Train"
        Type      = "Training"
        DependsOn = ["Preprocess"]
        Arguments = {
          AlgorithmSpecification = {
            TrainingImage     = local.sklearn_image
            TrainingInputMode = "File"
          }
          HyperParameters = {
            objective = "multi:softprob"
            num_class = "5"
            classes   = "none,scratch,particle,edge_chip,misalignment"
          }
          RoleArn = aws_iam_role.sagemaker_exec.arn
          InputDataConfig = [
            {
              ChannelName = "train"
              DataSource = {
                S3DataSource = {
                  S3DataType             = "S3Prefix"
                  S3Uri                  = "s3://${var.artifacts_bucket_name}/ml/cv/processed/"
                  S3DataDistributionType = "FullyReplicated"
                }
              }
              ContentType = "text/csv"
            }
          ]
          OutputDataConfig = {
            S3OutputPath = "s3://${var.artifacts_bucket_name}/ml/cv/models/"
          }
          ResourceConfig = {
            InstanceType   = { "Get" = "Parameters.TrainingInstanceType" }
            InstanceCount  = 1
            VolumeSizeInGB = 30
          }
          StoppingCondition = { MaxRuntimeInSeconds = 3600 }
        }
      },
      {
        Name      = "Evaluate"
        Type      = "Processing"
        DependsOn = ["Train"]
        Arguments = {
          ProcessingResources = {
            ClusterConfig = {
              InstanceType   = { "Get" = "Parameters.ProcessingInstanceType" }
              InstanceCount  = 1
              VolumeSizeInGB = 30
            }
          }
          AppSpecification = {
            ImageUri            = local.sklearn_image
            ContainerEntrypoint = ["python3", "/opt/ml/processing/code/evaluate.py"]
            ContainerArguments  = ["--workload", "cv", "--metric", "accuracy"]
          }
          RoleArn = aws_iam_role.sagemaker_exec.arn
          ProcessingInputs = [
            {
              InputName  = "input"
              AppManaged = false
              S3Input = {
                S3Uri       = "s3://${var.artifacts_bucket_name}/ml/cv/processed/"
                LocalPath   = "/opt/ml/processing/input"
                S3DataType  = "S3Prefix"
                S3InputMode = "File"
              }
            },
            {
              InputName  = "model"
              AppManaged = false
              S3Input = {
                S3Uri       = { "Get" = "Steps.Train.ModelArtifacts.S3ModelArtifacts" }
                LocalPath   = "/opt/ml/processing/model"
                S3DataType  = "S3Prefix"
                S3InputMode = "File"
              }
            }
          ]
          ProcessingOutputConfig = {
            Outputs = [
              {
                OutputName = "evaluation"
                S3Output = {
                  S3Uri        = "s3://${var.artifacts_bucket_name}/ml/cv/evaluation/"
                  LocalPath    = "/opt/ml/processing/output"
                  S3UploadMode = "EndOfJob"
                }
              }
            ]
          }
        }
        # D-013: PropertyFiles is a Processing step field, not a CreateProcessingJob argument.
        PropertyFiles = [
          {
            PropertyFileName = "EvaluationReport"
            OutputName       = "evaluation"
            FilePath         = "evaluation.json"
          }
        ]
      },
      {
        Name      = "ConditionalRegister"
        Type      = "Condition"
        DependsOn = ["Evaluate"]
        Arguments = {
          Conditions = [
            {
              Type = "GreaterThanOrEqualTo"
              LeftValue = {
                "Std:JsonGet" = {
                  Path = "metrics.accuracy.value"
                  PropertyFile = {
                    "Get" = "Steps.Evaluate.PropertyFiles.EvaluationReport"
                  }
                }
              }
              RightValue = { "Get" = "Parameters.MetricThreshold" }
            }
          ]
          IfSteps = [
            {
              Name = "RegisterModel"
              Type = "RegisterModel"
              Arguments = {
                ModelPackageGroupName = aws_sagemaker_model_package_group.defect_models.model_package_group_name
                ModelApprovalStatus   = { "Get" = "Parameters.ModelApprovalStatus" }
                InferenceSpecification = {
                  Containers = [
                    {
                      Image        = local.sklearn_image
                      ModelDataUrl = { "Get" = "Steps.Train.ModelArtifacts.S3ModelArtifacts" }
                    }
                  ]
                  SupportedContentTypes      = ["application/json", "text/csv"]
                  SupportedResponseMIMETypes = ["application/json"]
                }
              }
            }
          ]
          ElseSteps = []
        }
      }
    ]
  })
}

resource "aws_sagemaker_pipeline" "tabular" {
  pipeline_name         = local.pipeline_name_tabular
  pipeline_display_name = local.pipeline_name_tabular
  pipeline_description  = "Tabular yield anomaly detection: preprocess, train, evaluate, conditional register. D-013"
  pipeline_definition   = local.tabular_pipeline_definition
  role_arn              = aws_iam_role.sagemaker_exec.arn
  tags                  = local.tags
}

resource "aws_sagemaker_pipeline" "cv" {
  pipeline_name         = local.pipeline_name_cv
  pipeline_display_name = local.pipeline_name_cv
  pipeline_description  = "CV wafer-die defect classification: preprocess, train, evaluate, conditional register. D-013"
  pipeline_definition   = local.cv_pipeline_definition
  role_arn              = aws_iam_role.sagemaker_exec.arn
  tags                  = local.tags
}
