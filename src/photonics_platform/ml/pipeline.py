"""SageMaker Pipeline JSON definition builder (D-013).

Constructs a complete Pipeline definition for two workloads:

* tabular yield anomaly detection over curated wafer optical-test features
* CV wafer-die defect classification

Each definition has four stages: Preprocess, Train, Evaluate, and a
conditional Model Registry step that registers a package only when the
evaluation metric meets the configured F1/accuracy threshold.

The builder uses only the standard library so the Lambda zip stays free of
the SageMaker SDK and other heavy ML packages.
"""

from __future__ import annotations

import json
from typing import Any, Literal

TABULAR_WORKLOAD = "tabular"
CV_WORKLOAD = "cv"
Workload = Literal["tabular", "cv"]

PIPELINE_STAGES = ("Preprocess", "Train", "Evaluate", "ConditionalRegister")

TABULAR_FEATURES = (
    "insertion_loss_db",
    "return_loss_db",
    "wavelength_nm",
    "lot_yield",
)
CV_DEFECT_CLASSES = ("none", "scratch", "particle", "edge_chip", "misalignment")

# Placeholder image token. Terraform interpolates the regional sklearn image.
DEFAULT_SKLEARN_IMAGE = (
    "sklearn-image.dkr.ecr.ca-central-1.amazonaws.com/sagemaker-scikit-learn:1.2-1-cpu-py3"
)


def pipeline_name(environment: str, workload: Workload) -> str:
    """Return the environment-scoped SageMaker Pipeline name."""
    suffix = "tabular" if workload == TABULAR_WORKLOAD else "cv"
    return f"photonics-{environment}-ml-{suffix}"


def model_package_group_name(environment: str) -> str:
    return f"photonics-{environment}-defect-models"


def build_pipeline_definition(
    workload: Workload,
    *,
    environment: str = "dev",
    role_arn: str | None = None,
    curated_bucket: str | None = None,
    artifacts_bucket: str | None = None,
    image_uri: str = DEFAULT_SKLEARN_IMAGE,
    metric_threshold: float | None = None,
    region: str = "ca-central-1",
) -> dict[str, Any]:
    """Return a SageMaker Pipeline definition dict for ``workload``."""
    if workload not in (TABULAR_WORKLOAD, CV_WORKLOAD):
        raise ValueError("workload must be 'tabular' or 'cv'")

    curated = curated_bucket or f"photonics-{environment}-curated"
    artifacts = artifacts_bucket or f"photonics-{environment}-artifacts"
    execution_role = role_arn or f"photonics-{environment}-sagemaker-exec"
    threshold = (
        metric_threshold
        if metric_threshold is not None
        else (0.70 if workload == TABULAR_WORKLOAD else 0.75)
    )
    metric_name = "f1" if workload == TABULAR_WORKLOAD else "accuracy"
    prefix = f"ml/{workload}"
    input_uri = (
        f"s3://{curated}/curated/optical_tests/"
        if workload == TABULAR_WORKLOAD
        else f"s3://{artifacts}/{prefix}/images/"
    )
    processed_uri = f"s3://{artifacts}/{prefix}/processed/"
    eval_uri = f"s3://{artifacts}/{prefix}/evaluation/"
    model_uri = f"s3://{artifacts}/{prefix}/models/"
    features = list(TABULAR_FEATURES if workload == TABULAR_WORKLOAD else CV_DEFECT_CLASSES)

    definition: dict[str, Any] = {
        "Version": "2020-12-01",
        "Metadata": {
            "PhotonicsWorkload": workload,
            "PhotonicsEnvironment": environment,
            "PhotonicsRegion": region,
            "PhotonicsFeatures": ",".join(features),
            "PhotonicsDecision": "D-013",
        },
        "Parameters": [
            {
                "Name": "ProcessingInstanceType",
                "Type": "String",
                "DefaultValue": "ml.m5.xlarge",
            },
            {
                "Name": "TrainingInstanceType",
                "Type": "String",
                "DefaultValue": "ml.m5.xlarge",
            },
            {
                "Name": "InputDataUrl",
                "Type": "String",
                "DefaultValue": input_uri,
            },
            {
                "Name": "MetricThreshold",
                "Type": "Float",
                "DefaultValue": threshold,
            },
            {
                "Name": "ModelApprovalStatus",
                "Type": "String",
                "DefaultValue": "PendingManualApproval",
            },
        ],
        "PipelineExperimentConfig": {
            "ExperimentName": {"Get": "Execution.PipelineName"},
            "TrialName": {"Get": "Execution.PipelineExecutionId"},
        },
        "Steps": [
            _processing_step(
                name="Preprocess",
                role_arn=execution_role,
                image_uri=image_uri,
                input_uri={"Get": "Parameters.InputDataUrl"},
                output_uri=processed_uri,
                entrypoint="preprocess.py",
                workload=workload,
            ),
            _training_step(
                role_arn=execution_role,
                image_uri=image_uri,
                train_uri=processed_uri,
                model_uri=model_uri,
                workload=workload,
            ),
            _evaluation_step(
                role_arn=execution_role,
                image_uri=image_uri,
                processed_uri=processed_uri,
                model_uri=model_uri,
                eval_uri=eval_uri,
                workload=workload,
                metric_name=metric_name,
            ),
            _conditional_register_step(
                image_uri=image_uri,
                model_package_group=model_package_group_name(environment),
                metric_name=metric_name,
                workload=workload,
            ),
        ],
    }
    return definition


def pipeline_definition_json(
    workload: Workload,
    **kwargs: Any,
) -> str:
    """Serialize a pipeline definition with stable key ordering."""
    return json.dumps(build_pipeline_definition(workload, **kwargs), indent=2, sort_keys=True)


def _processing_step(
    *,
    name: str,
    role_arn: str,
    image_uri: str,
    input_uri: Any,
    output_uri: str,
    entrypoint: str,
    workload: str,
) -> dict[str, Any]:
    return {
        "Name": name,
        "Type": "Processing",
        "Arguments": {
            "ProcessingResources": {
                "ClusterConfig": {
                    "InstanceType": {"Get": "Parameters.ProcessingInstanceType"},
                    "InstanceCount": 1,
                    "VolumeSizeInGB": 30,
                }
            },
            "AppSpecification": {
                "ImageUri": image_uri,
                "ContainerEntrypoint": ["python3", f"/opt/ml/processing/code/{entrypoint}"],
                "ContainerArguments": ["--workload", workload],
            },
            "RoleArn": role_arn,
            "ProcessingInputs": [
                {
                    "InputName": "input",
                    "AppManaged": False,
                    "S3Input": {
                        "S3Uri": input_uri,
                        "LocalPath": "/opt/ml/processing/input",
                        "S3DataType": "S3Prefix",
                        "S3InputMode": "File",
                    },
                }
            ],
            "ProcessingOutputConfig": {
                "Outputs": [
                    {
                        "OutputName": "processed",
                        "S3Output": {
                            "S3Uri": output_uri,
                            "LocalPath": "/opt/ml/processing/output",
                            "S3UploadMode": "EndOfJob",
                        },
                    }
                ]
            },
            "StoppingCondition": {"MaxRuntimeInSeconds": 3600},
        },
    }


def _training_step(
    *,
    role_arn: str,
    image_uri: str,
    train_uri: str,
    model_uri: str,
    workload: str,
) -> dict[str, Any]:
    hyperparameters = (
        {
            "objective": "binary:logistic",
            "eval_metric": "auc",
            "features": ",".join(TABULAR_FEATURES),
        }
        if workload == TABULAR_WORKLOAD
        else {
            "objective": "multi:softprob",
            "num_class": str(len(CV_DEFECT_CLASSES)),
            "classes": ",".join(CV_DEFECT_CLASSES),
        }
    )
    return {
        "Name": "Train",
        "Type": "Training",
        "DependsOn": ["Preprocess"],
        "Arguments": {
            "AlgorithmSpecification": {
                "TrainingImage": image_uri,
                "TrainingInputMode": "File",
            },
            "HyperParameters": hyperparameters,
            "RoleArn": role_arn,
            "InputDataConfig": [
                {
                    "ChannelName": "train",
                    "DataSource": {
                        "S3DataSource": {
                            "S3DataType": "S3Prefix",
                            "S3Uri": train_uri,
                            "S3DataDistributionType": "FullyReplicated",
                        }
                    },
                    "ContentType": "text/csv",
                }
            ],
            "OutputDataConfig": {"S3OutputPath": model_uri},
            "ResourceConfig": {
                "InstanceType": {"Get": "Parameters.TrainingInstanceType"},
                "InstanceCount": 1,
                "VolumeSizeInGB": 30,
            },
            "StoppingCondition": {"MaxRuntimeInSeconds": 3600},
        },
    }


def _evaluation_step(
    *,
    role_arn: str,
    image_uri: str,
    processed_uri: str,
    model_uri: str,
    eval_uri: str,
    workload: str,
    metric_name: str,
) -> dict[str, Any]:
    step = _processing_step(
        name="Evaluate",
        role_arn=role_arn,
        image_uri=image_uri,
        input_uri=processed_uri,
        output_uri=eval_uri,
        entrypoint="evaluate.py",
        workload=workload,
    )
    step["DependsOn"] = ["Train"]
    arguments = step["Arguments"]
    arguments["ProcessingInputs"].append(
        {
            "InputName": "model",
            "AppManaged": False,
            "S3Input": {
                "S3Uri": {
                    "Get": "Steps.Train.ModelArtifacts.S3ModelArtifacts",
                },
                "LocalPath": "/opt/ml/processing/model",
                "S3DataType": "S3Prefix",
                "S3InputMode": "File",
            },
        }
    )
    arguments["ProcessingOutputConfig"]["Outputs"][0]["OutputName"] = "evaluation"
    # D-013: PropertyFiles is a Processing step field, not a CreateProcessingJob argument.
    step["PropertyFiles"] = [
        {
            "PropertyFileName": "EvaluationReport",
            "OutputName": "evaluation",
            "FilePath": "evaluation.json",
        }
    ]
    arguments["AppSpecification"]["ContainerArguments"] = [
        "--workload",
        workload,
        "--metric",
        metric_name,
        "--model-uri",
        model_uri,
    ]
    return step


def _conditional_register_step(
    *,
    image_uri: str,
    model_package_group: str,
    metric_name: str,
    workload: str,
) -> dict[str, Any]:
    problem_type = (
        "BinaryClassification" if workload == TABULAR_WORKLOAD else "MulticlassClassification"
    )
    return {
        "Name": "ConditionalRegister",
        "Type": "Condition",
        "DependsOn": ["Evaluate"],
        "Arguments": {
            "Conditions": [
                {
                    "Type": "GreaterThanOrEqualTo",
                    "LeftValue": {
                        "Std:JsonGet": {
                            "Path": f"metrics.{metric_name}.value",
                            "PropertyFile": {
                                "Get": "Steps.Evaluate.PropertyFiles.EvaluationReport"
                            },
                        }
                    },
                    "RightValue": {"Get": "Parameters.MetricThreshold"},
                }
            ],
            "IfSteps": [
                {
                    "Name": "RegisterModel",
                    "Type": "RegisterModel",
                    "Arguments": {
                        "ModelPackageGroupName": model_package_group,
                        "ModelApprovalStatus": {"Get": "Parameters.ModelApprovalStatus"},
                        "InferenceSpecification": {
                            "Containers": [
                                {
                                    "Image": image_uri,
                                    "ModelDataUrl": {
                                        "Get": "Steps.Train.ModelArtifacts.S3ModelArtifacts"
                                    },
                                }
                            ],
                            "SupportedContentTypes": ["application/json", "text/csv"],
                            "SupportedResponseMIMETypes": ["application/json"],
                        },
                        "ModelMetrics": {
                            "ModelQuality": {
                                "Statistics": {
                                    "ContentType": "application/json",
                                    "S3Uri": {
                                        "Std:Join": {
                                            "On": "",
                                            "Values": [
                                                {
                                                    "Get": (
                                                        "Steps.Evaluate.ProcessingOutputConfig"
                                                        ".Outputs['evaluation'].S3Output.S3Uri"
                                                    )
                                                },
                                                "/evaluation.json",
                                            ],
                                        }
                                    },
                                }
                            }
                        },
                        "MetadataProperties": {},
                        "CustomerMetadataProperties": {
                            "workload": workload,
                            "problem_type": problem_type,
                            "decision": "D-013",
                        },
                    },
                }
            ],
            "ElseSteps": [],
        },
    }
