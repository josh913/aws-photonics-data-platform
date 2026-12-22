"""SageMaker Pipeline JSON, drift monitor, CV inference, and retrain tests (D-013)."""

from __future__ import annotations

import json
from typing import Any

import pytest

from photonics_platform.ml.cv_inference import DEFECT_CLASSES, predict_defect
from photonics_platform.ml.drift import check_drift, population_stability_index
from photonics_platform.ml.pipeline import (
    PIPELINE_STAGES,
    build_pipeline_definition,
    pipeline_definition_json,
)
from photonics_platform.ml.retrain import handle_retrain_event, trigger_retrain


def _step_names(definition: dict[str, Any]) -> list[str]:
    return [step["Name"] for step in definition["Steps"]]


@pytest.mark.parametrize("workload", ["tabular", "cv"])
def test_pipeline_definition_has_four_stages_and_condition(workload: str) -> None:
    definition = build_pipeline_definition(workload, environment="dev")
    assert definition["Version"] == "2020-12-01"
    assert _step_names(definition) == list(PIPELINE_STAGES)
    types = {step["Name"]: step["Type"] for step in definition["Steps"]}
    assert types["Preprocess"] == "Processing"
    assert types["Train"] == "Training"
    assert types["Evaluate"] == "Processing"
    assert types["ConditionalRegister"] == "Condition"

    condition = definition["Steps"][3]["Arguments"]
    assert condition["Conditions"][0]["Type"] == "GreaterThanOrEqualTo"
    register = condition["IfSteps"][0]
    assert register["Name"] == "RegisterModel"
    assert register["Type"] == "RegisterModel"
    assert register["Arguments"]["ModelPackageGroupName"] == "photonics-dev-defect-models"
    assert condition["ElseSteps"] == []

    encoded = pipeline_definition_json(workload, environment="dev")
    parsed = json.loads(encoded)
    assert parsed["Steps"][1]["DependsOn"] == ["Preprocess"]
    json.dumps(parsed)


@pytest.mark.parametrize("workload", ["tabular", "cv"])
def test_evaluate_property_files_are_on_the_step(workload: str) -> None:
    definition = build_pipeline_definition(workload, environment="dev")
    evaluate = next(step for step in definition["Steps"] if step["Name"] == "Evaluate")
    assert "PropertyFiles" in evaluate
    assert "PropertyFiles" not in evaluate["Arguments"]
    assert evaluate["PropertyFiles"] == [
        {
            "PropertyFileName": "EvaluationReport",
            "OutputName": "evaluation",
            "FilePath": "evaluation.json",
        }
    ]
    json_get = definition["Steps"][3]["Arguments"]["Conditions"][0]["LeftValue"]["Std:JsonGet"]
    assert json_get["PropertyFile"]["Get"] == "Steps.Evaluate.PropertyFiles.EvaluationReport"
    assert definition["Steps"][3]["Arguments"]["Conditions"][0]["Type"] == "GreaterThanOrEqualTo"


def test_tabular_pipeline_uses_optical_features() -> None:
    definition = build_pipeline_definition("tabular")
    features = definition["Metadata"]["PhotonicsFeatures"]
    assert features == "insertion_loss_db,return_loss_db,wavelength_nm,lot_yield"
    hyper = definition["Steps"][1]["Arguments"]["HyperParameters"]
    assert "insertion_loss_db" in hyper["features"]
    path = definition["Steps"][3]["Arguments"]["Conditions"][0]["LeftValue"]["Std:JsonGet"]["Path"]
    assert path == "metrics.f1.value"


def test_cv_pipeline_uses_defect_classes_and_accuracy_gate() -> None:
    definition = build_pipeline_definition("cv")
    assert definition["Metadata"]["PhotonicsFeatures"] == ",".join(DEFECT_CLASSES)
    hyper = definition["Steps"][1]["Arguments"]["HyperParameters"]
    assert hyper["classes"] == "none,scratch,particle,edge_chip,misalignment"
    path = definition["Steps"][3]["Arguments"]["Conditions"][0]["LeftValue"]["Std:JsonGet"]["Path"]
    assert path == "metrics.accuracy.value"


def test_unknown_workload_is_rejected() -> None:
    with pytest.raises(ValueError, match="workload must be"):
        build_pipeline_definition("vision")  # type: ignore[arg-type]


def test_drift_monitor_no_drift_recommends_monitor() -> None:
    baseline = {
        "insertion_loss_mean": 1.20,
        "insertion_loss_std": 0.15,
        "defect_rate": 0.05,
        "insertion_loss_histogram": [0.1, 0.2, 0.4, 0.2, 0.1],
    }
    batch = {
        "insertion_loss_mean": 1.22,
        "insertion_loss_std": 0.16,
        "defect_rate": 0.051,
        "insertion_loss_histogram": [0.11, 0.19, 0.41, 0.19, 0.10],
    }
    report = check_drift(batch, baseline)
    assert report.drift_detected is False
    assert report.recommended_action == "monitor"
    assert report.metrics["insertion_loss_psi"]["drifted"] is False


def test_drift_monitor_detects_shift_and_recommends_retrain() -> None:
    baseline = {
        "insertion_loss_mean": 1.20,
        "insertion_loss_std": 0.10,
        "defect_rate": 0.04,
        "insertion_loss_histogram": [0.05, 0.15, 0.60, 0.15, 0.05],
    }
    batch = {
        "insertion_loss_mean": 2.10,
        "insertion_loss_std": 0.30,
        "defect_rate": 0.22,
        "insertion_loss_histogram": [0.40, 0.30, 0.15, 0.10, 0.05],
    }
    report = check_drift(batch, baseline)
    assert report.drift_detected is True
    assert report.recommended_action == "retrain"
    assert report.metrics["defect_rate_delta"]["drifted"] is True
    assert report.metrics["insertion_loss_zscore"]["score"] > 3.0


def test_psi_is_zero_for_identical_histograms() -> None:
    hist = [0.2, 0.3, 0.5]
    assert population_stability_index(hist, hist) == pytest.approx(0.0)


def test_local_cv_inference_is_deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CV_INFERENCE_MODE", "local")
    monkeypatch.delenv("SAGEMAKER_ENDPOINT_NAME", raising=False)
    features = {
        "wafer_lot": "LOT-001",
        "die_x": 4,
        "die_y": 5,
        "insertion_loss_db": 1.1,
        "return_loss_db": 48.0,
        "contrast_score": 0.9,
        "edge_gradient": 0.08,
        "spot_density": 0.03,
    }
    first = predict_defect(features)
    second = predict_defect(features)
    assert first == second
    assert first["inference_mode"] == "local"
    assert first["defect_class"] in DEFECT_CLASSES
    assert first["model_version"]
    assert pytest.approx(sum(first["probabilities"].values()), rel=1e-6) == 1.0
    assert first["confidence"] == first["probabilities"][first["defect_class"]]


def test_local_cv_inference_flags_particle_when_spots_dominate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CV_INFERENCE_MODE", "local")
    result = predict_defect(
        {
            "wafer_lot": "LOT-001",
            "die_x": 8,
            "die_y": 8,
            "insertion_loss_db": 2.4,
            "return_loss_db": 30.0,
            "contrast_score": 0.2,
            "edge_gradient": 0.1,
            "spot_density": 0.95,
        }
    )
    assert result["defect_class"] == "particle"


def test_sagemaker_cv_inference_parses_endpoint_json(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CV_INFERENCE_MODE", "sagemaker")
    monkeypatch.setenv("SAGEMAKER_ENDPOINT_NAME", "photonics-dev-cv")

    class FakeBody:
        def read(self) -> bytes:
            return json.dumps(
                {
                    "defect_class": "scratch",
                    "confidence": 0.91,
                    "probabilities": {
                        "none": 0.04,
                        "scratch": 0.91,
                        "particle": 0.03,
                        "edge_chip": 0.01,
                        "misalignment": 0.01,
                    },
                    "model_version": "cv-1",
                }
            ).encode("utf-8")

    class FakeRuntime:
        def invoke_endpoint(self, **kwargs: Any) -> dict[str, Any]:
            assert kwargs["EndpointName"] == "photonics-dev-cv"
            assert kwargs["ContentType"] == "application/json"
            return {"Body": FakeBody()}

    result = predict_defect(
        {
            "wafer_lot": "LOT-001",
            "die_x": 2,
            "die_y": 2,
            "insertion_loss_db": 1.4,
            "return_loss_db": 40.0,
            "contrast_score": 0.5,
            "edge_gradient": 0.7,
            "spot_density": 0.1,
        },
        runtime_client=FakeRuntime(),
    )
    assert result["inference_mode"] == "sagemaker"
    assert result["defect_class"] == "scratch"
    assert result["confidence"] == 0.91
    assert result["model_version"] == "cv-1"


def test_retrain_defaults_to_dry_run(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENABLE_LIVE_COMPUTE", "false")
    monkeypatch.delenv("SAGEMAKER_PIPELINE_NAME", raising=False)
    monkeypatch.delenv("SAGEMAKER_PIPELINE_NAME_CV", raising=False)
    result = trigger_retrain("cv", "manual interview check", dry_run=True)
    assert result.status == "dry_run"
    assert result.dry_run is True
    assert result.execution_arn is None
    assert result.pipeline_name == "photonics-dev-ml-cv"


def test_retrain_starts_pipeline_when_live(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENABLE_LIVE_COMPUTE", "true")
    monkeypatch.setenv("SAGEMAKER_PIPELINE_NAME_TABULAR", "photonics-prod-ml-tabular")

    class FakeSageMaker:
        def start_pipeline_execution(self, **kwargs: Any) -> dict[str, str]:
            assert kwargs["PipelineName"] == "photonics-prod-ml-tabular"
            return {"PipelineExecutionArn": "pipeline-execution-arn"}

    result = trigger_retrain(
        "tabular",
        "drift detected",
        dry_run=False,
        sagemaker_client=FakeSageMaker(),
    )
    assert result.status == "started"
    assert result.dry_run is False
    assert result.execution_arn == "pipeline-execution-arn"


def test_eventbridge_retrain_stays_dry_run_without_live_compute(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ENABLE_LIVE_COMPUTE", "false")
    monkeypatch.setenv("SAGEMAKER_PIPELINE_NAME_CV", "photonics-dev-ml-cv")
    payload = handle_retrain_event(
        {"source": "aws.s3", "detail-type": "Object Created", "detail": {}}
    )
    assert payload["source"] == "s3"
    assert all(item["status"] == "dry_run" for item in payload["results"])
