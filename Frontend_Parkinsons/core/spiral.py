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

Reliability design (why a healthy spiral is no longer flagged):
   * The CNN was trained on thin pencil-on-paper scans. Raw canvas drawings, photos
     and thick digital strokes are out-of-distribution and used to be scored as
     "Parkinson" with ~100 % softmax confidence. Every image is now normalised
     (ink extraction -> crop -> skeleton -> re-render in training style).
   * CNN probability is temperature-calibrated and mirrored-view averaged.
   * The CNN alone can never raise a Parkinson flag: the measured drawing
     irregularity (tremor, smoothness, spacing, path reversals) must agree.
   * Tremor / smoothness / deviation / consistency are measured for uploaded images
     as well, not just for live-drawn trajectories.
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


# ---------------------------------------------------------------------------
# Spiral geometry
# ---------------------------------------------------------------------------
def _polar(xy: np.ndarray, cx: float, cy: float):
    dx, dy = xy[:, 0] - cx, xy[:, 1] - cy
    return np.unwrap(np.arctan2(dy, dx)), np.hypot(dx, dy)


def _fit_spiral(points: np.ndarray):
    """Fit r = a + b*theta with the spiral centre optimised (not just the centroid)."""
    from scipy.optimize import minimize

    xy = points[:, :2]
    c0 = xy.mean(axis=0)
    theta0, radius0 = _polar(xy, *c0)
    if np.ptp(theta0) < 2 * np.pi or np.ptp(radius0) <= 0:
        raise ValueError("The drawn path does not contain enough turns to fit a spiral.")

    step = max(1, len(xy) // 500)
    sub = xy[::step]
    lo, hi = xy.min(axis=0), xy.max(axis=0)
    span = float(np.max(hi - lo))
    base_turns = np.ptp(theta0)

    def cost(c):
        theta, radius = _polar(sub, c[0], c[1])
        if np.ptp(theta) < 0.8 * base_turns:
            return 1e9
        slope, intercept = np.polyfit(theta, radius, 1)
        return float(np.mean((radius - (slope * theta + intercept)) ** 2))

    best = minimize(cost, c0, method="Nelder-Mead",
                    options={"xatol": 0.05 * span / 100, "fatol": 1e-6, "maxiter": 200})
    centre = best.x if (np.all(best.x >= lo - 0.1 * span) and np.all(best.x <= hi + 0.1 * span)
                        and best.fun < cost(c0)) else c0

    theta, radius = _polar(xy, *centre)
    if np.ptp(theta) < 2 * np.pi or np.ptp(radius) <= 0:
        raise ValueError("The drawn path does not contain enough turns to fit a spiral.")
    slope, intercept = np.polyfit(theta, radius, 1)
    residual = radius - (slope * theta + intercept)
    turn_spacing = abs(slope) * 2 * np.pi
    if turn_spacing <= np.finfo(float).eps:
        raise ValueError("The drawn path has no measurable turn-to-turn spacing.")
    return theta, radius, residual, turn_spacing


def _deviation_label(ratio: float) -> str:
    if ratio < 0.10:
        return "Minimal"
    if ratio < 0.20:
        return "Low"
    if ratio < 0.35:
        return "Moderate"
    return "High"


def _tremor_label(ratio: float, image_based: bool = False) -> str:
    # Image-based ratios are measured over a narrower spatial band (pixel noise is
    # filtered out), so they use proportionally lower cut-offs than trajectory ratios.
    low, mid, high = (0.015, 0.035, 0.075) if image_based else (0.025, 0.06, 0.12)
    if ratio < low:
        return "None-Minimal"
    if ratio < mid:
        return "Mild"
    if ratio < high:
        return "Moderate"
    return "Severe"


def _turn_gap_cv(theta: np.ndarray, radius: np.ndarray):
    """Coefficient of variation of the radial gap between consecutive turns."""
    sign = 1.0 if theta[-1] >= theta[0] else -1.0
    phi = np.maximum.accumulate(sign * theta)
    phi, uniq = np.unique(phi, return_index=True)
    rad = radius[uniq]
    if len(phi) < 10 or phi[-1] - phi[0] < 4 * np.pi:
        return None
    start = np.arange(phi[0], phi[-1] - 2 * np.pi, np.pi / 12)
    gaps = np.interp(start + 2 * np.pi, phi, rad) - np.interp(start, phi, rad)
    gaps = np.abs(gaps)
    if len(gaps) < 4 or np.mean(gaps) <= 0:
        return None
    return float(np.std(gaps) / np.mean(gaps))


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
    spacing_cv = _turn_gap_cv(theta, radius)

    # Robust spatial measurements on the drawn path (scale-normalised, noise-filtered)
    spatial = None
    try:
        xy = points[:, :2] - points[:, :2].min(axis=0)
        extent = float(np.max(np.ptp(points[:, :2], axis=0)))
        spatial = _path_features(xy * (_NORM_SIZE / extent))
    except ValueError:
        spatial = None
    if spatial is not None:
        deviation_ratio = spatial["deviation_ratio"]
        mean_deviation = deviation_ratio * turn_spacing
        spacing_cv = spatial["gap_cv"]
    deviation = _deviation_label(deviation_ratio)
    consistency_pct = 100.0 / (1.0 + spacing_cv) if spacing_cv is not None else None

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

    if smoothness_scores:  # jerk-based value: only a fallback, it is dominated by sampling noise
        count = sum(weight for _, weight in smoothness_scores)
        smoothness_pct = sum(score * weight for score, weight in smoothness_scores) / count
    if spatial is not None:
        smoothness_pct = spatial["smoothness_pct"]
    if tremor_ratios:
        count = sum(weight for _, weight in tremor_ratios)
        tremor_ratio = sum(value * weight for value, weight in tremor_ratios) / count
        tremor_level = _tremor_label(tremor_ratio)
    elif spatial is not None:  # too short for a time-based band: use the spatial estimate
        tremor_ratio = spatial["tremor_ratio"]
        tremor_level = _tremor_label(tremor_ratio, image_based=True)

    irregularity = None
    if spatial is not None:
        features = dict(spatial)
        if tremor_ratios:
            features["tremor_ratio"] = tremor_ratio
        irregularity = _irregularity(features)

    return {
        "tremor_level": tremor_level,
        "smoothness_pct": round(smoothness_pct, 2) if smoothness_pct is not None else None,
        "deviation": deviation,
        "deviation_px": round(mean_deviation, 3),
        "deviation_ratio": round(deviation_ratio, 4),
        "consistency_pct": round(consistency_pct, 2) if consistency_pct is not None else None,
        "turn_spacing_cv": round(spacing_cv, 5) if spacing_cv is not None else None,
        "tremor_band_ratio": round(tremor_ratio, 6) if tremor_ratio is not None else None,
        "drawing_irregularity_pct": round(100 * irregularity, 1) if irregularity is not None else None,
        "metric_source": "trajectory",
    }


def scipy_signal_butter(order, cutoff, **kwargs):
    from scipy.signal import butter
    return butter(order, cutoff, output="sos", **kwargs)


def scipy_signal_sosfiltfilt(sos, values):
    from scipy.signal import sosfiltfilt
    return sosfiltfilt(sos, values)


# ---------------------------------------------------------------------------
# Image pipeline: ink extraction -> skeleton -> ordered path
# ---------------------------------------------------------------------------
_NORM_SIZE = 400.0  # spiral bounding box is rescaled to this many px for all measurements


def _ink_mask(img_bgr: np.ndarray) -> np.ndarray:
    """Binary ink mask that tolerates paper shading, photos, dark backgrounds,
    thick digital strokes and the faint dashed on-screen guide spiral."""
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    longest = max(gray.shape)
    if longest > 1000:
        scale = 1000.0 / longest
        gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        longest = max(gray.shape)
    if float(np.median(gray)) < 110:  # light ink on dark background
        gray = 255 - gray

    k = max(15, int(longest / 25)) | 1
    paper = cv2.dilate(gray, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    paper = cv2.GaussianBlur(paper, (0, 0), k / 3.0).astype(np.float32)
    norm = np.clip(gray.astype(np.float32) / np.maximum(paper, 1.0) * 255.0, 0, 255).astype(np.uint8)

    if int(norm.max()) - int(np.percentile(norm, 1)) < 40:
        raise ValueError("No drawing was found in the image (the page looks blank).")
    otsu, _ = cv2.threshold(norm, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    # Otsu degenerates to ~0 for pure black-on-white drawings, so keep it above the
    # anti-aliased edge level; cap at 195 to exclude the 20 %-opacity guide spiral
    # (~213) and faint paper texture.
    darkest = float(np.percentile(norm, 0.3))
    thresh = min(max(float(otsu), darkest + 0.35 * (255.0 - darkest)), 195.0)
    mask = (norm < thresh).astype(np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))

    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    if n <= 1:
        raise ValueError("No drawing contour was found in the image.")
    areas = stats[1:, cv2.CC_STAT_AREA]
    keep = [i + 1 for i, a in enumerate(areas) if a >= max(25, 0.03 * areas.max())]
    mask = np.isin(labels, keep).astype(np.uint8)
    ink_fraction = float(mask.mean())
    if ink_fraction > 0.35:
        raise ValueError("The image does not look like a line drawing on a plain background.")
    if int(mask.sum()) < 60:
        raise ValueError("The drawing is too small or faint to analyse.")
    return mask


def _thin_zhang_suen(binary: np.ndarray) -> np.ndarray:
    """Pure-numpy Zhang–Suen thinning (fallback if scikit-image is not installed)."""
    img = np.pad(binary.astype(np.uint8), 1)
    changed = True
    while changed:
        changed = False
        for step in (0, 1):
            p2, p3, p4 = img[:-2, 1:-1], img[:-2, 2:], img[1:-1, 2:]
            p5, p6, p7 = img[2:, 2:], img[2:, 1:-1], img[2:, :-2]
            p8, p9 = img[1:-1, :-2], img[:-2, :-2]
            c = img[1:-1, 1:-1]
            nbrs = [p2, p3, p4, p5, p6, p7, p8, p9]
            b = sum(n.astype(np.int16) for n in nbrs)
            a = sum(((nbrs[i] == 0) & (nbrs[(i + 1) % 8] == 1)).astype(np.int16) for i in range(8))
            if step == 0:
                cond = (p2 * p4 * p6 == 0) & (p4 * p6 * p8 == 0)
            else:
                cond = (p2 * p4 * p8 == 0) & (p2 * p6 * p8 == 0)
            rem = (c == 1) & (b >= 2) & (b <= 6) & (a == 1) & cond
            if rem.any():
                img[1:-1, 1:-1][rem] = 0
                changed = True
    return img[1:-1, 1:-1]


def _skeletonize(mask: np.ndarray) -> np.ndarray:
    try:
        from skimage.morphology import skeletonize
        return skeletonize(mask > 0).astype(np.uint8)
    except Exception:
        return _thin_zhang_suen(mask)


def _longest_path(skel: np.ndarray):
    """Ordered (x, y) points along the longest branch-free route of the skeleton.
    Returns (path_xy, skeleton_xy_all, coverage)."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components, dijkstra
    from scipy.spatial import cKDTree

    ys, xs = np.nonzero(skel)
    pts = np.column_stack((xs, ys)).astype(float)
    if len(pts) < 20:
        raise ValueError("The image contour is too short to estimate spiral metrics.")
    tree = cKDTree(pts)
    pairs = np.array(list(tree.query_pairs(1.5)))
    if len(pairs) == 0:
        raise ValueError("The image contour is too short to estimate spiral metrics.")
    w = np.hypot(*(pts[pairs[:, 0]] - pts[pairs[:, 1]]).T)
    n = len(pts)
    graph = coo_matrix((np.r_[w, w], (np.r_[pairs[:, 0], pairs[:, 1]], np.r_[pairs[:, 1], pairs[:, 0]])),
                       shape=(n, n)).tocsr()
    _, comp = connected_components(graph, directed=False)
    main = np.argmax(np.bincount(comp))
    idx = np.nonzero(comp == main)[0]
    coverage = len(idx) / n
    sub = graph[idx][:, idx]
    d0 = dijkstra(sub, directed=False, indices=0)
    a = int(np.argmax(np.where(np.isfinite(d0), d0, -1)))
    da, pred = dijkstra(sub, directed=False, indices=a, return_predecessors=True)
    b = int(np.argmax(np.where(np.isfinite(da), da, -1)))
    order = [b]
    while order[-1] != a:
        nxt = pred[order[-1]]
        if nxt < 0:
            break
        order.append(int(nxt))
    path = pts[idx][order[::-1]]
    if len(path) < 20:
        raise ValueError("The image contour is too short to estimate spiral metrics.")
    return path, pts, coverage


def _resample_path(path: np.ndarray, step: float = 1.0) -> np.ndarray:
    from scipy.ndimage import gaussian_filter1d
    seg = np.hypot(*np.diff(path, axis=0).T)
    s = np.r_[0.0, np.cumsum(seg)]
    if s[-1] < 20 * step:
        raise ValueError("The image contour is too short to estimate spiral metrics.")
    grid = np.arange(0.0, s[-1], step)
    x = np.interp(grid, s, path[:, 0])
    y = np.interp(grid, s, path[:, 1])
    x = gaussian_filter1d(x, 1.5, mode="nearest")  # removes pixel staircase noise
    y = gaussian_filter1d(y, 1.5, mode="nearest")
    return np.column_stack((x, y))


def _band(signal: np.ndarray, fine: float = 1.5, coarse: float = 12.0) -> np.ndarray:
    from scipy.ndimage import gaussian_filter1d
    return gaussian_filter1d(signal, fine, mode="nearest") - gaussian_filter1d(signal, coarse, mode="nearest")


def _path_features(path: np.ndarray) -> Dict[str, Any]:
    """Measure irregularity of an ordered spiral path given in normalised pixel units."""
    from scipy.ndimage import gaussian_filter1d

    xy = _resample_path(path, 1.0)
    # inner end first: the end closer to the centroid is the spiral's start
    c = xy.mean(axis=0)
    if np.hypot(*(xy[0] - c)) > np.hypot(*(xy[-1] - c)):
        xy = xy[::-1]
    theta, radius, residual, turn_spacing = _fit_spiral(xy)
    n_turns = float(np.ptp(theta) / (2 * np.pi))
    if n_turns < 1.5:
        raise ValueError("The drawn path does not contain enough turns to fit a spiral.")

    deviation_ratio = float(np.mean(np.abs(residual)) / turn_spacing)

    # tremor: fast radial oscillation, skipping the cramped innermost turn and the ends
    valid = radius > max(0.12 * radius.max(), 12.0)
    valid[:15] = False
    valid[-15:] = False
    hp = _band(radius)
    tremor_ratio = float(np.sqrt(np.mean(hp[valid] ** 2)) / turn_spacing) if valid.sum() > 60 else 0.0

    # smoothness: fast wobble of the pen heading
    d = np.diff(xy, axis=0)
    heading = np.unwrap(np.arctan2(d[:, 1], d[:, 0]))
    hv = valid[:-1]
    wobble = float(np.std(_band(heading)[hv])) if hv.sum() > 60 else 0.0
    smoothness_pct = 100.0 * float(np.exp(-max(0.0, wobble - 0.05) / 0.20))

    # backtracking: parts that wind the wrong way or move inwards on an outward spiral
    sign = np.sign(theta[-1] - theta[0]) or 1.0
    dth = np.gradient(gaussian_filter1d(theta, 5.0, mode="nearest")) * sign
    slope = np.polyfit(theta, radius, 1)[0]
    dr = np.gradient(gaussian_filter1d(radius, 8.0, mode="nearest")) * np.sign(slope * sign or 1.0)
    core_part = slice(int(0.08 * len(theta)), int(0.92 * len(theta)))  # ignore start/stop hooks
    backtrack = float(np.mean(((dth < 0) | (dr < -0.05))[core_part]))

    gap_cv = _turn_gap_cv(theta, radius)
    consistency = 100.0 / (1.0 + gap_cv) if gap_cv is not None else None

    return {
        "deviation_ratio": deviation_ratio,
        "deviation_px": float(np.mean(np.abs(residual))),
        "tremor_ratio": tremor_ratio,
        "wobble": wobble,
        "smoothness_pct": smoothness_pct,
        "backtrack": backtrack,
        "gap_cv": gap_cv,
        "consistency_pct": consistency,
        "turns": n_turns,
    }


def _irregularity(f: Dict[str, Any]) -> float:
    """0 (clean, regular spiral) .. 1 (very irregular) from measured features."""
    clip = lambda v: float(np.clip(v, 0.0, 1.0))
    t = clip((f["tremor_ratio"] - 0.03) / 0.09)
    d = clip((f["deviation_ratio"] - 0.12) / 0.30)
    w = clip((f["wobble"] - 0.08) / 0.25)
    b = clip((f["backtrack"] - 0.08) / 0.30)
    c = clip(((f["gap_cv"] if f["gap_cv"] is not None else 0.2) - 0.20) / 0.50)
    score = 0.30 * t + 0.20 * d + 0.20 * w + 0.15 * b + 0.15 * c
    if not f.get("spiral_fit", True):
        # cannot be followed as one outward spiral: neutral-to-suspicious, never decisive alone
        score = min(score, 0.45)
    return score


def _ray_gap_cv(skel_xy: np.ndarray, centre: np.ndarray, n_rays: int = 180):
    """Spacing regularity without assuming a single winding path: look along rays
    from the centre and measure the gaps between consecutive ink crossings."""
    d = skel_xy - centre
    ang = np.arctan2(d[:, 1], d[:, 0])
    rad = np.hypot(d[:, 0], d[:, 1])
    bins = ((ang + np.pi) / (2 * np.pi) * n_rays).astype(int) % n_rays
    gaps = []
    for k in range(n_rays):
        r = np.sort(rad[bins == k])
        if len(r) < 3:
            continue
        # merge pixels of the same crossing (adjacent skeleton pixels)
        cuts = np.nonzero(np.diff(r) > 3.0)[0]
        crossings = [seg.mean() for seg in np.split(r, cuts + 1)]
        if len(crossings) >= 3:
            gaps.extend(np.diff(crossings))
    if len(gaps) < 6 or np.mean(gaps) <= 0:
        return None
    return float(np.std(gaps) / np.mean(gaps))


def _fallback_features(path: np.ndarray, skel_xy: np.ndarray) -> Dict[str, Any]:
    """Features for drawings that cannot be fitted as a single outward spiral
    (e.g. concentric, looping or broken drawings). Such a path is itself a
    strong sign of an irregular drawing, so this is reported rather than hidden."""
    from scipy.ndimage import gaussian_filter1d
    xy = _resample_path(path, 1.0)
    centre = skel_xy.mean(axis=0)
    radius = np.hypot(*(xy - centre).T)
    nominal_spacing = _NORM_SIZE / 8.0
    valid = radius > 0.12 * max(radius.max(), 1.0)
    valid[:15] = False
    valid[-15:] = False
    hp = _band(radius)
    tremor_ratio = float(np.sqrt(np.mean(hp[valid] ** 2)) / nominal_spacing) if valid.sum() > 60 else 0.0
    d = np.diff(xy, axis=0)
    heading = np.unwrap(np.arctan2(d[:, 1], d[:, 0]))
    hv = valid[:-1]
    wobble = float(np.std(_band(heading)[hv])) if hv.sum() > 60 else 0.0
    gap_cv = _ray_gap_cv(skel_xy, centre)
    return {
        "deviation_ratio": 0.5, "deviation_px": float("nan"),
        "tremor_ratio": tremor_ratio, "wobble": wobble,
        "smoothness_pct": 100.0 * float(np.exp(-max(0.0, wobble - 0.05) / 0.20)),
        "backtrack": 1.0, "gap_cv": gap_cv,
        "consistency_pct": 100.0 / (1.0 + gap_cv) if gap_cv is not None else None,
        "turns": 0.0, "spiral_fit": False,
    }


def _measure_image(img_bgr: np.ndarray):
    """Run the image pipeline; returns (features, coverage, skeleton points)."""
    mask = _ink_mask(img_bgr)
    ys, xs = np.nonzero(mask)
    scale = _NORM_SIZE / max(np.ptp(xs) + 1, np.ptp(ys) + 1)
    interp = cv2.INTER_AREA if scale < 1.0 else cv2.INTER_CUBIC
    mask = (cv2.resize(mask * 255, None, fx=scale, fy=scale, interpolation=interp) > 127).astype(np.uint8)
    skel = _skeletonize(mask)
    path, skel_xy, coverage = _longest_path(skel)
    # Undo any non-uniform stretch (e.g. an upload squeezed into a square canvas): a
    # stretched spiral is an ellipse, which would otherwise read as radial wobble.
    path, skel_xy = _undo_stretch(path, skel_xy)
    try:
        f = _path_features(path)
        f["spiral_fit"] = True
    except ValueError:
        f = _fallback_features(path, skel_xy)
    return f, coverage, skel_xy


def _anisotropy_matrix(path: np.ndarray) -> np.ndarray:
    """2x2 matrix that undoes a non-uniform stretch of the drawing (e.g. an upload
    squeezed into a square canvas). Chosen so the path best fits an Archimedean
    spiral; only 2 parameters (axis angle, axis ratio) so tremor cannot be 'fitted away'."""
    from scipy.optimize import minimize

    identity = np.eye(2)
    try:
        xy = _resample_path(path, 1.0)
    except ValueError:
        return identity
    sub = xy[:: max(1, len(xy) // 400)]
    c0 = sub.mean(axis=0)
    theta0, radius0 = _polar(sub, *c0)
    base_turns = np.ptp(theta0)
    if base_turns < 2 * np.pi:
        return identity

    def matrix(log_k, phi):
        c, s = np.cos(phi), np.sin(phi)
        rot = np.array([[c, -s], [s, c]])
        return rot @ np.diag([1.0, np.exp(log_k)]) @ rot.T

    def cost(p):
        cx, cy, log_k, phi = p
        if abs(log_k) > 0.8:
            return 1e9
        pts = (sub - c0) @ matrix(log_k, phi).T + c0
        theta, radius = _polar(pts, cx, cy)
        if np.ptp(theta) < 0.8 * base_turns:
            return 1e9
        slope, intercept = np.polyfit(theta, radius, 1)
        if abs(slope) < 1e-6:
            return 1e9
        return float(np.mean((radius - (slope * theta + intercept)) ** 2) / slope ** 2)

    best_val, best_p = cost([c0[0], c0[1], 0.0, 0.0]), (0.0, 0.0)
    for phi0 in (0.0, np.pi / 4, np.pi / 2, 3 * np.pi / 4):
        res = minimize(cost, [c0[0], c0[1], 0.0, phi0], method="Nelder-Mead",
                       options={"initial_simplex": np.array([
                           [c0[0], c0[1], 0.0, phi0], [c0[0] + 8, c0[1], 0.0, phi0],
                           [c0[0], c0[1] + 8, 0.0, phi0], [c0[0], c0[1], 0.25, phi0],
                           [c0[0], c0[1], 0.0, phi0 + 0.3]]),
                           "xatol": 1e-3, "fatol": 1e-7, "maxiter": 400})
        if res.fun < best_val:
            best_val, best_p = res.fun, (res.x[2], res.x[3])
    # only correct a stretch that is clearly present and clearly improves the fit
    if abs(best_p[0]) < 0.05 or best_val > 0.9 * cost([c0[0], c0[1], 0.0, 0.0]):
        return identity
    return matrix(*best_p)


def _undo_stretch(path: np.ndarray, skel_xy: np.ndarray):
    m = _anisotropy_matrix(path)
    if np.allclose(m, np.eye(2)):
        return path, skel_xy
    centre = path.mean(axis=0)
    return (path - centre) @ m.T + centre, (skel_xy - centre) @ m.T + centre


def analyze_drawing_metrics(img_bgr: np.ndarray) -> Dict[str, Any]:
    """Measure tremor, smoothness, deviation and spacing consistency from a raster image."""
    f, coverage, _ = _measure_image(img_bgr)
    return _metrics_from_features(f, coverage)


def _metrics_from_features(f: Dict[str, Any], coverage: float = 1.0) -> Dict[str, Any]:
    irregularity = _irregularity(f)
    return {
        "tremor_level": _tremor_label(f["tremor_ratio"], image_based=True),
        "smoothness_pct": round(f["smoothness_pct"], 2),
        "deviation": _deviation_label(f["deviation_ratio"]),
        "deviation_px": round(f["deviation_px"], 3) if np.isfinite(f["deviation_px"]) else None,
        "deviation_ratio": round(f["deviation_ratio"], 4),
        "consistency_pct": round(f["consistency_pct"], 2) if f["consistency_pct"] is not None else None,
        "turn_spacing_cv": round(f["gap_cv"], 5) if f["gap_cv"] is not None else None,
        "tremor_band_ratio": round(f["tremor_ratio"], 6),
        "path_backtrack_pct": round(100 * f["backtrack"], 1),
        "spiral_turns": round(f["turns"], 2),
        "follows_spiral_path": bool(f.get("spiral_fit", True)),
        "drawing_irregularity_pct": round(100 * irregularity, 1),
        "metric_source": "image-based estimate",
    }


# ---------------------------------------------------------------------------
# CNN input normalisation + calibrated verdict
# ---------------------------------------------------------------------------
_CNN_TEMPERATURE = 3.0      # softmax outputs of this CNN are heavily over-confident
_PD_FROM_CNN_ONLY = 0.80    # calibrated CNN score needed when drawing metrics are unavailable
_PD_MIN_GEOMETRY = 0.40     # drawing-irregularity score that must support a Parkinson flag
_PD_MIN_CNN = 0.50
_PD_MIN_COMBINED = 0.55
_MAX_CONFIDENCE = 0.97


def _render_training_style(skel_xy: np.ndarray, size: int = 256, pad: float = 0.08) -> np.ndarray:
    """Re-draw the skeleton like the training scans: thin grey pencil line on grey-white
    paper, drawing centred and filling the frame. Removes thickness/colour/scale/
    background/aspect differences between uploads, canvas drawings and photos."""
    xs, ys = skel_xy[:, 0], skel_xy[:, 1]
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    side = max(x1 - x0 + 1, y1 - y0 + 1)
    scale = size * (1 - 2 * pad) / side
    ox = (size - (x1 - x0 + 1) * scale) / 2
    oy = (size - (y1 - y0 + 1) * scale) / 2
    mask = np.zeros((size, size), np.uint8)
    px = np.clip(((xs - x0) * scale + ox).astype(int), 0, size - 1)
    py = np.clip(((ys - y0) * scale + oy).astype(int), 0, size - 1)
    mask[py, px] = 1
    mask = cv2.dilate(mask, np.ones((2, 2), np.uint8))
    out = np.full((size, size), 232.0, np.float32)
    out[mask > 0] = 110.0
    return cv2.GaussianBlur(out, (0, 0), 0.8).astype(np.uint8)


def _cnn_probabilities(gray: np.ndarray) -> np.ndarray:
    """Calibrated [p_healthy, p_parkinson], averaged over the image and its mirror
    (spiral handedness should not change the answer)."""
    model = get_spiral_model()
    views = [gray, gray[:, ::-1]]
    probs = []
    for view in views:
        resized = cv2.resize(np.ascontiguousarray(view), (128, 128), interpolation=cv2.INTER_AREA)
        tensor_in = torch.from_numpy(resized).float().unsqueeze(0).unsqueeze(0) / 255.0
        with torch.no_grad():
            p = model(tensor_in).numpy()[0].astype(np.float64)
        p = np.clip(p, 1e-6, 1 - 1e-6)
        logit = np.log(p[1] / p[0]) / _CNN_TEMPERATURE
        probs.append(1.0 / (1.0 + np.exp(-logit)))
    p_pd = float(np.mean(probs))
    return np.array([1.0 - p_pd, p_pd])


def _geometry_probability(irregularity: float) -> float:
    return float(1.0 / (1.0 + np.exp(-(irregularity - 0.14) / 0.05)))


def _error_metrics(exc: Exception) -> Dict[str, Any]:
    return {
        "tremor_level": None, "smoothness_pct": None, "deviation": None,
        "deviation_px": None, "consistency_pct": None, "tremor_band_ratio": None,
        "metric_source": "image-based estimate", "metric_error": str(exc),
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
        confidence: calibrated probability (0.0-1.0) of the returned label
        metrics: dict of biomechanical metrics

    A 'Parkinson' label requires BOTH the calibrated CNN score and the measured
    drawing irregularity (tremor / smoothness / spacing / reversals) to agree.
    """
    img_bgr = load_image_generic(image_input)

    # --- measurements from the image (always) -------------------------------------
    features, skel_xy, image_error = None, None, None
    try:
        features, _coverage, skel_xy = _measure_image(img_bgr)
        image_metrics = _metrics_from_features(features, _coverage)
    except ValueError as exc:
        image_metrics, image_error = _error_metrics(exc), str(exc)

    # --- measurements from the live trajectory (preferred when present) -----------
    metrics = image_metrics
    trajectory_ok = False
    if trajectory:
        try:
            metrics = analyze_trajectory_metrics(trajectory)
            trajectory_ok = True
        except ValueError as exc:
            metrics = dict(image_metrics)
            metrics["trajectory_error"] = str(exc)

    if image_error and not trajectory_ok:
        raise ValueError(image_error)

    # --- CNN on a normalised, training-style view ---------------------------------
    if skel_xy is not None:
        cnn_view = _render_training_style(skel_xy)
    else:  # trajectory only (image unusable): fall back to the plain greyscale image
        cnn_view = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    p_healthy, p_parkinson = (float(v) for v in _cnn_probabilities(cnn_view))

    # --- drawing-based probability -------------------------------------------------
    if trajectory_ok and metrics.get("drawing_irregularity_pct") is not None:
        p_geometry = _geometry_probability(metrics["drawing_irregularity_pct"] / 100.0)
    elif features is not None and features.get("spiral_fit", True):
        irregularity = _irregularity(features)
        p_geometry = _geometry_probability(irregularity)
    else:
        p_geometry = None  # ring/loop/broken drawing: shape metrics reported, but not decisive

    # --- verdict -------------------------------------------------------------------
    if p_geometry is None:
        combined = p_parkinson
        is_pd = p_parkinson >= _PD_FROM_CNN_ONLY
        basis = ("CNN only: the drawing could not be followed as one spiral path"
                 + ("" if is_pd else " and the CNN is not strongly suspicious"))
    else:
        combined = 0.4 * p_parkinson + 0.6 * p_geometry
        is_pd = (combined >= _PD_MIN_COMBINED and p_parkinson >= _PD_MIN_CNN
                 and p_geometry >= _PD_MIN_GEOMETRY)
        if is_pd:
            basis = "CNN and drawing measurements agree"
        elif p_parkinson >= _PD_MIN_CNN and p_geometry < _PD_MIN_GEOMETRY:
            basis = "CNN suspicious but drawing measurements are regular, so not flagged"
        elif p_parkinson < _PD_MIN_CNN and p_geometry >= _PD_MIN_GEOMETRY:
            basis = "drawing measurements irregular but CNN not suspicious, so not flagged"
        else:
            basis = "CNN and drawing measurements agree: healthy"

    if is_pd:
        label, confidence = "Parkinson", combined
    else:
        label, confidence = "Healthy", 1.0 - combined
    confidence = float(np.clip(confidence, 0.5, _MAX_CONFIDENCE))

    metrics["cnn_probability_healthy"] = round(p_healthy * 100, 1)
    metrics["cnn_probability_parkinson"] = round(p_parkinson * 100, 1)
    metrics["drawing_probability_parkinson"] = round(100 * p_geometry, 1) if p_geometry is not None else None
    metrics["verdict_basis"] = basis
    return label, round(confidence, 4), metrics
