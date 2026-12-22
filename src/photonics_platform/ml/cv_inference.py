"""Dual-mode CV wafer-die defect inference (D-013).

``local`` mode is the default in ``dev`` and on Lambda. It runs a
deterministic pure-Python linear classifier over extracted die inspection
features and never loads torch, scikit-learn, or scipy.

``sagemaker`` mode invokes ``sagemaker-runtime`` when
``CV_INFERENCE_MODE=sagemaker`` and ``SAGEMAKER_ENDPOINT_NAME`` is set.
"""

from __future__ import annotations

import json
import math
import os
from typing import Any

DEFECT_CLASSES = ("none", "scratch", "particle", "edge_chip", "misalignment")
LOCAL_MODEL_VERSION = "local-heuristic-0.5.0"
DEFAULT_INFERENCE_MODE = "local"


class CvInferenceError(RuntimeError):
    """Raised when SageMaker inference cannot be completed."""


def inference_mode() -> str:
    return os.environ.get("CV_INFERENCE_MODE", DEFAULT_INFERENCE_MODE).strip().lower() or "local"


def sagemaker_endpoint_name() -> str:
    return os.environ.get("SAGEMAKER_ENDPOINT_NAME", "").strip()


def model_version() -> str:
    return os.environ.get("MODEL_VERSION", LOCAL_MODEL_VERSION).strip() or LOCAL_MODEL_VERSION


def predict_defect(
    features: dict[str, Any],
    *,
    runtime_client: Any | None = None,
) -> dict[str, Any]:
    """Classify one die. Uses SageMaker only when mode and endpoint are set."""
    mode = inference_mode()
    endpoint = sagemaker_endpoint_name()
    if mode == "sagemaker" and endpoint:
        return _predict_sagemaker(features, endpoint=endpoint, runtime_client=runtime_client)
    return _predict_local(features)


def _predict_local(features: dict[str, Any]) -> dict[str, Any]:
    logits = _local_logits(features)
    probabilities = _softmax(logits)
    defect_class = max(probabilities, key=probabilities.get)
    return {
        "defect_class": defect_class,
        "confidence": probabilities[defect_class],
        "probabilities": probabilities,
        "inference_mode": "local",
        "model_version": model_version(),
        "wafer_lot": features.get("wafer_lot"),
        "die_x": features.get("die_x"),
        "die_y": features.get("die_y"),
    }


def _predict_sagemaker(
    features: dict[str, Any],
    *,
    endpoint: str,
    runtime_client: Any | None,
) -> dict[str, Any]:
    client = runtime_client
    if client is None:
        import boto3

        client = boto3.client("sagemaker-runtime")

    try:
        response = client.invoke_endpoint(
            EndpointName=endpoint,
            ContentType="application/json",
            Accept="application/json",
            Body=json.dumps(features).encode("utf-8"),
        )
        payload = json.loads(response["Body"].read().decode("utf-8"))
    except Exception as exc:  # noqa: BLE001 - surface any runtime failure as API 502
        raise CvInferenceError(f"SageMaker endpoint invocation failed: {exc}") from exc

    probabilities = payload.get("probabilities") or {}
    if not isinstance(probabilities, dict) or not probabilities:
        defect_class = str(payload.get("defect_class") or payload.get("predicted_label") or "none")
        confidence = float(payload.get("confidence") or payload.get("score") or 0.0)
        probabilities = {name: 0.0 for name in DEFECT_CLASSES}
        if defect_class in probabilities:
            probabilities[defect_class] = confidence
    else:
        probabilities = {str(key): float(value) for key, value in probabilities.items()}
        defect_class = str(payload.get("defect_class") or max(probabilities, key=probabilities.get))
        confidence = float(payload.get("confidence") or probabilities.get(defect_class, 0.0))

    return {
        "defect_class": defect_class,
        "confidence": confidence,
        "probabilities": probabilities,
        "inference_mode": "sagemaker",
        "model_version": str(payload.get("model_version") or model_version()),
        "wafer_lot": features.get("wafer_lot"),
        "die_x": features.get("die_x"),
        "die_y": features.get("die_y"),
    }


def _local_logits(features: dict[str, Any]) -> dict[str, float]:
    insertion = float(features.get("insertion_loss_db") or 0.0)
    return_loss = float(features.get("return_loss_db") or 0.0)
    contrast = float(features.get("contrast_score") or 0.0)
    edge = float(features.get("edge_gradient") or 0.0)
    spots = float(features.get("spot_density") or 0.0)
    die_x = int(features.get("die_x") or 0)
    die_y = int(features.get("die_y") or 0)
    on_edge = 1.0 if die_x <= 1 or die_y <= 1 or die_x >= 20 or die_y >= 20 else 0.0

    return {
        "none": 2.4 + 1.6 * contrast - 0.35 * insertion - 1.2 * spots - 0.8 * edge,
        "scratch": -0.4 + 2.2 * edge + 0.15 * insertion - 0.4 * spots,
        "particle": -0.6 + 2.6 * spots + 0.2 * insertion - 0.3 * contrast,
        "edge_chip": -1.0 + 1.8 * edge * on_edge + 1.4 * on_edge + 0.1 * insertion,
        "misalignment": (
            -0.8
            + 0.25 * abs(insertion - 1.5)
            + 0.02 * max(0.0, 35.0 - return_loss)
            + 0.4 * (1.0 - contrast)
        ),
    }


def _softmax(logits: dict[str, float]) -> dict[str, float]:
    peak = max(logits.values())
    exps = {name: math.exp(value - peak) for name, value in logits.items()}
    total = sum(exps.values())
    return {name: value / total for name, value in exps.items()}
