"""
core/spiral.py — Motor Assessment & Spiral / Wave Drawing Classifier
====================================================================
Implements:
1. Deep Learning CNN Inference (Trained PyTorch model converted from parkinson_disease_detection.h5)
2. Biomechanical trajectory analysis:
   - Archimedean radial deviation ($r = a + b \\theta$)
   - Micro-tremor frequency & amplitude extraction
   - Path smoothness and line consistency scoring
3. Lead glue-code signature:
   detect_spiral_drawing(image_input) -> (label, confidence, metrics)
"""

import io
import math
from pathlib import Path
from typing import Dict, Any, Tuple, Union

import cv2
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

MODEL_PATH = Path(__file__).resolve().parent.parent / "models" / "spiral_model.pt"


class SpiralCNN(nn.Module):
    """Deep CNN Architecture for Parkinson's vs Healthy drawing classification."""
    def __init__(self):
        super().__init__()
        self.conv1 = nn.Conv2d(1, 128, 5, padding=2)
        self.pool1 = nn.MaxPool2d(9, stride=3)
        self.conv2 = nn.Conv2d(128, 64, 5, padding=2)
        self.pool2 = nn.MaxPool2d(7, stride=3)
        self.conv3 = nn.Conv2d(64, 32, 3, padding=1)
        self.pool3 = nn.MaxPool2d(5, stride=2)
        self.conv4 = nn.Conv2d(32, 32, 3, padding=1)
        self.pool4 = nn.MaxPool2d(3, stride=2)
        self.fc1 = nn.Linear(32, 64)
        self.fc3 = nn.Linear(64, 2)

    def forward(self, x):
        x = F.relu(self.conv1(x))
        x = self.pool1(x)
        x = F.relu(self.conv2(x))
        x = self.pool2(x)
        x = F.relu(self.conv3(x))
        x = self.pool3(x)
        x = F.relu(self.conv4(x))
        x = self.pool4(x)
        x = torch.flatten(x, 1)
        x = F.relu(self.fc1(x))
        x = self.fc3(x)
        return F.softmax(x, dim=1)


_MODEL = None


def get_spiral_model() -> SpiralCNN:
    """Loads and caches the PyTorch spiral classifier."""
    global _MODEL
    if _MODEL is None:
        if not MODEL_PATH.is_file():
            raise FileNotFoundError(f"Trained spiral CNN weights not found: {MODEL_PATH}")
        model = SpiralCNN()
        state_dict = torch.load(str(MODEL_PATH), map_location="cpu")
        model.load_state_dict(state_dict)
        model.eval()
        _MODEL = model
    return _MODEL


def _composite_white(img: np.ndarray) -> np.ndarray:
    if img.ndim == 2:
        return cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    if img.shape[2] == 4:
        color = img[:, :, :3].astype(np.float32)
        alpha = img[:, :, 3:4].astype(np.float32) / 255.0
        return np.clip(color * alpha + 255.0 * (1.0 - alpha), 0, 255).astype(np.uint8)
    return img


def load_image_generic(img_input: Union[str, Path, bytes, np.ndarray]) -> np.ndarray:
    """Decode an image and composite transparency onto white."""
    if isinstance(img_input, np.ndarray):
        return _composite_white(img_input)
    if isinstance(img_input, (str, Path)):
        data = np.fromfile(str(img_input), dtype=np.uint8)
        img = cv2.imdecode(data, cv2.IMREAD_UNCHANGED)
        if img is None:
            raise ValueError(f"Could not load image file from {img_input}")
        return _composite_white(img)
    if isinstance(img_input, bytes):
        img = cv2.imdecode(np.frombuffer(img_input, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
        if img is None:
            raise ValueError("Could not decode image from provided byte buffer")
        return _composite_white(img)
    raise TypeError(f"Unsupported image input type: {type(img_input)}")


def _as_strokes(trajectory):
    if trajectory is None:
        return []
    if isinstance(trajectory, dict):
        trajectory = trajectory.get("strokes", [])
    if trajectory and isinstance(trajectory[0], dict):
        trajectory = [trajectory]
    return [
        np.asarray([[float(p["x"]), float(p["y"]), float(p["t"])] for p in stroke], dtype=float)
        for stroke in trajectory
        if stroke
    ]


def _fit_spiral(points: np.ndarray):
    cx, cy = np.mean(points[:, :2], axis=0)
    dx, dy = points[:, 0] - cx, points[:, 1] - cy
    radius = np.hypot(dx, dy)
    theta = np.unwrap(np.arctan2(dy, dx))
    if np.ptp(theta) < 2 * np.pi or np.ptp(radius) <= 0:
        raise ValueError("The drawn path does not contain enough turns to fit a spiral.")
    slope, intercept = np.polyfit(theta, radius, 1)
    residual = radius - (slope * theta + intercept)
    turn_spacing = abs(slope) * 2 * np.pi
    if turn_spacing <= np.finfo(float).eps:
        raise ValueError("The drawn path has no measurable turn-to-turn spacing.")
    return theta, radius, residual, turn_spacing


def analyze_trajectory_metrics(trajectory) -> Dict[str, Any]:
    """Compute movement metrics from timestamped (x, y, t) stroke points."""
    strokes = _as_strokes(trajectory)
    if not strokes or sum(len(stroke) for stroke in strokes) < 20:
        raise ValueError("Draw a spiral with at least 20 timestamped points.")
    if any(not np.isfinite(stroke).all() for stroke in strokes):
        raise ValueError("Trajectory points must contain finite x, y, and t values.")
    if any(len(stroke) > 1 and np.any(np.diff(stroke[:, 2]) <= 0) for stroke in strokes):
        raise ValueError("Trajectory timestamps must increase within each stroke.")

    points = np.concatenate(strokes, axis=0)
    theta, radius, residual, turn_spacing = _fit_spiral(points)
    mean_deviation = float(np.mean(np.abs(residual)))
    deviation_ratio = mean_deviation / turn_spacing
    if deviation_ratio < 0.10:
        deviation = "Minimal"
    elif deviation_ratio < 0.20:
        deviation = "Low"
    elif deviation_ratio < 0.35:
        deviation = "Moderate"
    else:
        deviation = "High"

    turn_ids = np.floor((theta - theta.min()) / (2 * np.pi)).astype(int)
    turn_radii = [float(np.mean(radius[turn_ids == turn])) for turn in np.unique(turn_ids)]
    spacings = np.abs(np.diff(turn_radii))
    if len(spacings) >= 2 and np.mean(spacings) > 0:
        spacing_cv = float(np.std(spacings) / np.mean(spacings))
        consistency_pct = 100.0 / (1.0 + spacing_cv)
    else:
        spacing_cv = None
        consistency_pct = None

    positive_deltas = [np.diff(stroke[:, 2]) for stroke in strokes if len(stroke) > 1]
    if not positive_deltas:
        raise ValueError("Trajectory timestamps are required to calculate movement metrics.")
    tremor_level = None
    tremor_ratio = None
    smoothness_pct = None

    smoothness_scores = []
    tremor_ratios = []
    offset = 0
    for stroke in strokes:
        stroke_residual = residual[offset:offset + len(stroke)]
        offset += len(stroke)
        if len(stroke) < 20:
            continue
        duration = float(stroke[-1, 2] - stroke[0, 2])
        deltas = np.diff(stroke[:, 2])
        median_dt = float(np.median(deltas))
        if duration <= 0 or median_dt <= 0:
            continue
        uniform_rate = min(1.0 / median_dt, 120.0)
        uniform_time = np.arange(stroke[0, 2], stroke[-1, 2], 1.0 / uniform_rate)
        if len(uniform_time) < 20:
            continue
        x = np.interp(uniform_time, stroke[:, 2], stroke[:, 0])
        y = np.interp(uniform_time, stroke[:, 2], stroke[:, 1])
        radial_residual = np.interp(uniform_time, stroke[:, 2], stroke_residual)

        velocity = np.gradient(np.column_stack((x, y)), 1.0 / uniform_rate, axis=0)
        acceleration = np.gradient(velocity, 1.0 / uniform_rate, axis=0)
        jerk = np.gradient(acceleration, 1.0 / uniform_rate, axis=0)
        path_length = float(np.sum(np.hypot(np.diff(x), np.diff(y))))
        if path_length > 0:
            normalized_jerk = (
                duration ** 5 * float(np.sum(np.sum(jerk ** 2, axis=1)) / uniform_rate)
                / (path_length ** 2)
            )
            smoothness_scores.append(
                (100.0 * float(np.exp(-np.log1p(normalized_jerk) / 8.0)), len(uniform_time))
            )

        if uniform_rate / 2 > 12 and len(radial_residual) > uniform_rate:
            sos = scipy_signal_butter(4, [4, 12], fs=uniform_rate, btype="bandpass")
            oscillation = scipy_signal_sosfiltfilt(sos, radial_residual)
            tremor_ratios.append(
                (float(np.sqrt(np.mean(oscillation ** 2)) / turn_spacing), len(oscillation))
            )

    if smoothness_scores:
        count = sum(weight for _, weight in smoothness_scores)
        smoothness_pct = sum(score * weight for score, weight in smoothness_scores) / count
    if tremor_ratios:
        count = sum(weight for _, weight in tremor_ratios)
        tremor_ratio = sum(value * weight for value, weight in tremor_ratios) / count
        if tremor_ratio < 0.025:
            tremor_level = "None-Minimal"
        elif tremor_ratio < 0.06:
            tremor_level = "Mild"
        elif tremor_ratio < 0.12:
            tremor_level = "Moderate"
        else:
            tremor_level = "Severe"

    return {
        "tremor_level": tremor_level,
        "smoothness_pct": round(smoothness_pct, 2) if smoothness_pct is not None else None,
        "deviation": deviation,
        "deviation_px": round(mean_deviation, 3),
        "consistency_pct": round(consistency_pct, 2) if consistency_pct is not None else None,
        "turn_spacing_cv": round(spacing_cv, 5) if spacing_cv is not None else None,
        "tremor_band_ratio": round(tremor_ratio, 6) if tremor_ratio is not None else None,
        "metric_source": "trajectory",
    }


def scipy_signal_butter(order, cutoff, **kwargs):
    from scipy.signal import butter
    return butter(order, cutoff, output="sos", **kwargs)


def scipy_signal_sosfiltfilt(sos, values):
    from scipy.signal import sosfiltfilt
    return sosfiltfilt(sos, values)


def analyze_drawing_metrics(img_bgr: np.ndarray) -> Dict[str, Any]:
    """Estimate shape metrics from a raster image; timing-dependent tremor is unavailable."""
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    mean_val = np.mean(gray)
    if mean_val > 127:
        _, binary = cv2.threshold(gray, 200, 255, cv2.THRESH_BINARY_INV)
    else:
        _, binary = cv2.threshold(gray, 50, 255, cv2.THRESH_BINARY)

    # Find stroke contours
    contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not contours:
        raise ValueError("No drawing contour was found in the image.")

    largest_contour = max(contours, key=cv2.contourArea)
    pts = largest_contour.squeeze().astype(float)
    if pts.ndim != 2 or len(pts) < 20:
        raise ValueError("The image contour is too short to estimate spiral metrics.")
    theta, radius, residual, turn_spacing = _fit_spiral(np.column_stack((pts, np.zeros(len(pts)))))
    deviation_ratio = float(np.mean(np.abs(residual)) / turn_spacing)
    curvature = np.diff(np.unwrap(np.arctan2(np.diff(pts[:, 1]), np.diff(pts[:, 0]))))
    roughness = float(np.std(curvature)) if len(curvature) else None
    smoothness_pct = 100.0 / (1.0 + roughness) if roughness is not None else None
    turn_ids = np.floor((theta - theta.min()) / (2 * np.pi)).astype(int)
    turn_radii = [float(np.mean(radius[turn_ids == turn])) for turn in np.unique(turn_ids)]
    spacings = np.abs(np.diff(turn_radii))
    consistency_pct = None
    if len(spacings) >= 2 and np.mean(spacings) > 0:
        consistency_pct = 100.0 / (1.0 + float(np.std(spacings) / np.mean(spacings)))
    deviation = (
        "Minimal" if deviation_ratio < 0.10 else
        "Low" if deviation_ratio < 0.20 else
        "Moderate" if deviation_ratio < 0.35 else "High"
    )
    return {
        "tremor_level": None,
        "smoothness_pct": round(smoothness_pct, 2) if smoothness_pct is not None else None,
        "deviation": deviation,
        "deviation_px": round(float(np.mean(np.abs(residual))), 3),
        "consistency_pct": round(consistency_pct, 2) if consistency_pct is not None else None,
        "tremor_band_ratio": None,
        "metric_source": "image-based estimate",
    }


def detect_spiral_drawing(
    image_input: Union[str, Path, bytes, np.ndarray],
    trajectory=None,
) -> Tuple[str, float, Dict[str, Any]]:
    """
    Lead's required function signature:
    detect_spiral_drawing(image_input) -> (label, confidence, metrics)

    Returns:
        label: 'Healthy' or 'Parkinson'
        confidence: probability between 0.0 and 1.0
        metrics: dict of biomechanical metrics
    """
    img_bgr = load_image_generic(image_input)
    if trajectory:
        metrics = analyze_trajectory_metrics(trajectory)
    else:
        try:
            metrics = analyze_drawing_metrics(img_bgr)
        except ValueError as exc:
            metrics = {
                "tremor_level": None,
                "smoothness_pct": None,
                "deviation": None,
                "deviation_px": None,
                "consistency_pct": None,
                "tremor_band_ratio": None,
                "metric_source": "image-based estimate",
                "metric_error": str(exc),
            }

    # Preprocess for CNN
    img_gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    resized = cv2.resize(img_gray, (128, 128))
    tensor_in = torch.from_numpy(resized).float().unsqueeze(0).unsqueeze(0) / 255.0

    model = get_spiral_model()
    with torch.no_grad():
        probs = model(tensor_in).numpy()[0]

    # Model labels: 0: Healthy, 1: Parkinson
    p_healthy = float(probs[0])
    p_parkinson = float(probs[1])

    if p_parkinson > p_healthy:
        label = "Parkinson"
        confidence = p_parkinson
    else:
        label = "Healthy"
        confidence = p_healthy

    metrics["cnn_probability_healthy"] = round(p_healthy * 100, 1)
    metrics["cnn_probability_parkinson"] = round(p_parkinson * 100, 1)

    return label, round(confidence, 4), metrics
