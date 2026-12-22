"""SageMaker Pipelines framework, drift monitor, and CV inference (D-013)."""

from photonics_platform.ml.cv_inference import (
    DEFECT_CLASSES,
    CvInferenceError,
    predict_defect,
)
from photonics_platform.ml.drift import DriftReport, check_drift
from photonics_platform.ml.pipeline import (
    CV_WORKLOAD,
    PIPELINE_STAGES,
    TABULAR_WORKLOAD,
    build_pipeline_definition,
    pipeline_definition_json,
)
from photonics_platform.ml.retrain import RetrainResult, trigger_retrain

__all__ = [
    "CV_WORKLOAD",
    "DEFECT_CLASSES",
    "PIPELINE_STAGES",
    "TABULAR_WORKLOAD",
    "CvInferenceError",
    "DriftReport",
    "RetrainResult",
    "build_pipeline_definition",
    "check_drift",
    "pipeline_definition_json",
    "predict_defect",
    "trigger_retrain",
]
