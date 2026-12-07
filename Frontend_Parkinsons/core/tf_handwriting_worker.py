"""
Persistent TensorFlow/Keras inference worker for ParkinSense handwriting models.

Runs inside a Python environment that has TensorFlow installed (e.g. Python 3.10)
and communicates over newline-delimited JSON on stdin/stdout so the main FastAPI
process can run under any Python version without blocking or reloading models per
request.
"""

from __future__ import annotations

import base64
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")

import numpy as np
import tensorflow as tf


DEFAULT_LETTERS: List[str] = [chr(c) for c in range(65, 91)] + [chr(c) for c in range(97, 123)]


def load_vocab(vocab_path: Optional[str]) -> List[str]:
    if vocab_path:
        p = Path(vocab_path)
        if p.is_file():
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, list) and len(data) >= 2:
                return [str(x) for x in data]
    return DEFAULT_LETTERS


def preprocess_bytes(raw_bytes: bytes, img_size: int, channels_out: int) -> np.ndarray:
    """
    Preprocess uploaded image bytes consistently with training while preserving
    shaky strokes and original letter structures.
    """
    img = tf.io.decode_image(raw_bytes, expand_animations=False)
    img = tf.cast(img, tf.float32)

    ch = int(img.shape[-1])
    if ch == 4:
        rgb = img[..., :3]
        alpha = img[..., 3:4] / 255.0
        img = rgb * alpha + 255.0 * (1.0 - alpha)
    elif ch == 1 and channels_out == 3:
        img = tf.image.grayscale_to_rgb(img)
    elif ch == 3 and channels_out == 1:
        img = tf.image.rgb_to_grayscale(img)
    elif ch not in (1, 3, 4):
        img = img[..., :3]
        if channels_out == 1:
            img = tf.image.rgb_to_grayscale(img)

    if channels_out == 1 and int(img.shape[-1]) == 3:
        img = tf.image.rgb_to_grayscale(img)
    elif channels_out == 3 and int(img.shape[-1]) == 1:
        img = tf.image.grayscale_to_rgb(img)

    h, w = int(img.shape[0]), int(img.shape[1])
    if h != img_size or w != img_size:
        scale = min(img_size / h, img_size / w)
        new_h = max(1, int(round(h * scale)))
        new_w = max(1, int(round(w * scale)))
        resized = tf.image.resize(
            img, [new_h, new_w], method=tf.image.ResizeMethod.BICUBIC, antialias=True
        )
        resized = tf.clip_by_value(resized, 0.0, 255.0)
        pad_top = (img_size - new_h) // 2
        pad_bottom = img_size - new_h - pad_top
        pad_left = (img_size - new_w) // 2
        pad_right = img_size - new_w - pad_left
        img = tf.pad(
            resized,
            [[pad_top, pad_bottom], [pad_left, pad_right], [0, 0]],
            mode="CONSTANT",
            constant_values=255.0,
        )

    return np.expand_dims(img.numpy().astype(np.float32), axis=0)


def _decode_gray_2d(raw_bytes: bytes) -> np.ndarray:
    """Decode raw image bytes to a 2D float32 grayscale array [0, 255] with white alpha composite."""
    img = tf.io.decode_image(raw_bytes, expand_animations=False)
    img = tf.cast(img, tf.float32)
    ch = int(img.shape[-1])
    if ch == 4:
        rgb = img[..., :3]
        alpha = img[..., 3:4] / 255.0
        img = tf.image.rgb_to_grayscale(rgb * alpha + 255.0 * (1.0 - alpha))
    elif ch == 3:
        img = tf.image.rgb_to_grayscale(img)
    elif ch != 1:
        img = tf.image.rgb_to_grayscale(img[..., :3])
    return img.numpy().squeeze(axis=-1).astype(np.float32)


def _crop_and_pad_square(patch: np.ndarray, img_size: int, box_frac: float = 0.54) -> np.ndarray:
    """Resize a tightly cropped glyph into ~54% of img_size and center on white (255) paper."""
    h, w = patch.shape[:2]
    if h == img_size and w == img_size:
        return patch.reshape(1, img_size, img_size, 1).astype(np.float32)
    target_span = img_size * box_frac if (box_frac and 0.2 < box_frac < 0.95) else float(img_size)
    scale = min(target_span / max(1, h), target_span / max(1, w))
    new_h = max(1, int(round(h * scale)))
    new_w = max(1, int(round(w * scale)))
    t = tf.image.resize(
        patch.reshape(1, h, w, 1),
        [new_h, new_w],
        method=tf.image.ResizeMethod.BICUBIC,
        antialias=True,
    )
    t = tf.clip_by_value(t, 0.0, 255.0).numpy().squeeze(axis=0).squeeze(axis=-1)
    canvas = np.full((img_size, img_size), 255.0, dtype=np.float32)
    top = (img_size - new_h) // 2
    left = (img_size - new_w) // 2
    canvas[top:top + new_h, left:left + new_w] = t
    return canvas.reshape(1, img_size, img_size, 1).astype(np.float32)


def _extract_runs_from_band(
    band_ink: np.ndarray,
    band_gray: np.ndarray,
    ocr_size: int,
    first_sep: str = "",
) -> List[Tuple[np.ndarray, str]]:
    """Extract horizontal character batches from a single line band with separator prefixes."""
    bh, bw = band_ink.shape
    col_counts = np.sum(band_ink, axis=0)
    has_col = col_counts > 0
    runs: List[Tuple[int, int]] = []
    in_run = False
    start_x = 0
    blank_gap = 0
    for x, active in enumerate(has_col):
        if active:
            if not in_run:
                start_x = x
                in_run = True
            blank_gap = 0
        elif in_run:
            blank_gap += 1
            if blank_gap >= 3:
                runs.append((start_x, x - blank_gap))
                in_run = False
    if in_run:
        runs.append((start_x, bw - 1))

    valid_runs: List[Tuple[int, int]] = []
    for (x0, x1) in runs:
        if np.sum(band_ink[:, x0:x1 + 1]) < 12:
            continue
        ys = np.where(np.any(band_ink[:, x0:x1 + 1], axis=1))[0]
        gh = max(1, int(ys.max()) - int(ys.min()) + 1)
        gw = x1 - x0 + 1
        # Only split touching cursive runs significantly wider than a single wide 'm'/'W' (w/h > 2.2)
        if gw > gh * 2.2:
            sub_stack = [(x0, x1)]
            split_done: List[Tuple[int, int]] = []
            while sub_stack:
                sx0, sx1 = sub_stack.pop(0)
                sw = sx1 - sx0 + 1
                if sw <= gh * 2.1:
                    split_done.append((sx0, sx1))
                    continue
                margin = max(4, int(sw * 0.25))
                mid_cols = col_counts[sx0 + margin:sx1 - margin + 1]
                if mid_cols.size > 0 and int(np.min(mid_cols)) <= max(2, int(gh * 0.12)):
                    cut = sx0 + margin + int(np.argmin(mid_cols))
                    if cut > sx0 + 3 and sx1 > cut + 3:
                        sub_stack.insert(0, (cut + 1, sx1))
                        sub_stack.insert(0, (sx0, cut - 1))
                        continue
                split_done.append((sx0, sx1))
            valid_runs.extend(split_done)
        else:
            valid_runs.append((x0, x1))

    if not valid_runs:
        return []

    batches: List[Tuple[np.ndarray, str]] = []
    char_widths = [x1 - x0 + 1 for x0, x1 in valid_runs]
    med_w = float(np.median(char_widths)) if char_widths else 20.0
    prev_x1 = None
    for idx_r, (x0, x1) in enumerate(valid_runs):
        ys = np.where(np.any(band_ink[:, x0:x1 + 1], axis=1))[0]
        y0, y1 = int(ys.min()), int(ys.max())
        # Tight crop on the isolated glyph prevents neighbor stroke bleed, while box_frac=0.54
        # matches the ~45-62px margin scale used inside the 128x128 training dataset.
        crop = band_gray[y0:y1 + 1, x0:x1 + 1]
        if idx_r == 0:
            sep = first_sep
        else:
            gap_before = (x0 - prev_x1) if prev_x1 is not None else 0
            sep = " " if (prev_x1 is not None and gap_before > max(6.0, med_w * 0.45)) else ""
        batches.append((_crop_and_pad_square(crop, ocr_size, box_frac=0.54), sep))
        prev_x1 = x1
    return batches


def _segment_ocr_batches(raw_bytes: bytes, ocr_size: int) -> List[Tuple[np.ndarray, str]]:
    """
    Prepare 1 or more character crops for the 52-class OCR model:
    - Single 128x128 character -> keeps exact framing.
    - Single-line multi-letter -> splits horizontally (`small l`, `m b`).
    - Multi-line paragraphs -> splits vertically by line band first, then per-character horizontally.
    Returns list of (batch_tensor, separator_before_str).
    """
    gray = _decode_gray_2d(raw_bytes)
    h, w = gray.shape
    paper = float(np.percentile(gray, 88)) if gray.size else 255.0
    if float(np.mean(gray)) > 200.0 and float(np.min(gray)) < 130.0:
        ink = gray < max(175.0, paper - 35.0)
    else:
        import cv2
        bg = cv2.GaussianBlur(gray, (0, 0), sigmaX=25)
        ink = (bg - gray) > 18.0

    if not np.any(ink):
        return [(_crop_and_pad_square(gray, ocr_size), "")]

    # First detect horizontal line bands for multi-line paragraph images
    row_counts = np.sum(ink, axis=1)
    min_row_px = 3 if w >= 400 else 2
    has_row = row_counts >= min_row_px
    if not np.any(has_row):
        has_row = row_counts > 0

    line_bands: List[Tuple[int, int]] = []
    in_band = False
    start_y = 0
    row_gap = 0
    for y, active in enumerate(has_row):
        if active:
            if not in_band:
                start_y = y
                in_band = True
            row_gap = 0
        elif in_band:
            row_gap += 1
            if row_gap > 6:
                line_bands.append((start_y, y - row_gap))
                in_band = False
    if in_band:
        line_bands.append((start_y, h - 1))

    line_bands = [(y0, y1) for (y0, y1) in line_bands if (y1 - y0 + 1) >= 6 and np.sum(ink[y0:y1 + 1, :]) >= 12]
    if len(line_bands) >= 2:
        all_batches: List[Tuple[np.ndarray, str]] = []
        for idx_l, (ly0, ly1) in enumerate(line_bands):
            pad_y = max(4, int(round((ly1 - ly0 + 1) * 0.15)))
            ya, yb = max(0, ly0 - pad_y), min(h, ly1 + pad_y + 1)
            line_batches = _extract_runs_from_band(
                ink[ya:yb, :],
                gray[ya:yb, :],
                ocr_size,
                first_sep="\n" if idx_l > 0 and all_batches else "",
            )
            all_batches.extend(line_batches)
            if len(all_batches) >= 64:
                all_batches = all_batches[:64]
                break
        if all_batches:
            return all_batches

    col_counts = np.sum(ink, axis=0)
    has_col = col_counts > 0
    runs: List[Tuple[int, int]] = []
    in_run = False
    start_x = 0
    blank_gap = 0
    for x, active in enumerate(has_col):
        if active:
            if not in_run:
                start_x = x
                in_run = True
            blank_gap = 0
        elif in_run:
            blank_gap += 1
            if blank_gap >= 3:
                runs.append((start_x, x - blank_gap))
                in_run = False
    if in_run:
        runs.append((start_x, w - 1))

    valid_runs = [(x0, x1) for (x0, x1) in runs if np.sum(ink[:, x0:x1 + 1]) >= 12]
    if not valid_runs:
        return [(_crop_and_pad_square(gray, ocr_size), "")]

    if len(valid_runs) == 1:
        x0, x1 = valid_runs[0]
        ys = np.where(np.any(ink[:, x0:x1 + 1], axis=1))[0]
        y0, y1 = int(ys.min()), int(ys.max())
        glyph_h, glyph_w = (y1 - y0 + 1), (x1 - x0 + 1)
        if h <= 140 and w <= 140 and max(glyph_h, glyph_w) >= 36:
            return [(preprocess_bytes(raw_bytes, img_size=ocr_size, channels_out=1), "")]
        crop = gray[y0:y1 + 1, x0:x1 + 1]
        return [(_crop_and_pad_square(crop, ocr_size, box_frac=0.54), "")]

    return _extract_runs_from_band(ink, gray, ocr_size, first_sep="")[:64]


class HandwritingEngine:
    """Loads and runs the Parkinson's handwriting classifier and optional OCR model."""

    def __init__(
        self,
        classifier_path: Optional[str],
        ocr_path: Optional[str],
        vocab_path: Optional[str] = None,
    ) -> None:
        self.classifier_path = Path(classifier_path) if classifier_path else None
        self.ocr_path = Path(ocr_path) if ocr_path else None
        self.vocab = load_vocab(vocab_path)
        self.classifier_model = None
        self.ocr_model = None

        if self.classifier_path and self.classifier_path.is_file():
            self.classifier_model = tf.keras.models.load_model(self.classifier_path, compile=False)
            sz = int(self.classifier_model.input_shape[1] or 128)
            ch = int(self.classifier_model.input_shape[-1] or 3)
            self.classifier_model(np.zeros((1, sz, sz, ch), dtype=np.float32), training=False)
        if self.ocr_path and self.ocr_path.is_file():
            self.ocr_model = tf.keras.models.load_model(self.ocr_path, compile=False)
            osz = int(self.ocr_model.input_shape[1] or 128)
            och = int(self.ocr_model.input_shape[-1] or 1)
            self.ocr_model(np.zeros((1, osz, osz, och), dtype=np.float32), training=False)

    def maybe_reload_ocr(self, ocr_path: Optional[str], vocab_path: Optional[str] = None) -> None:
        if self.ocr_model is None and ocr_path:
            p = Path(ocr_path)
            if p.is_file():
                self.ocr_path = p
                self.vocab = load_vocab(vocab_path)
                self.ocr_model = tf.keras.models.load_model(p, compile=False)
                osz = int(self.ocr_model.input_shape[1] or 128)
                och = int(self.ocr_model.input_shape[-1] or 1)
                self.ocr_model(np.zeros((1, osz, osz, och), dtype=np.float32), training=False)

    def predict(self, raw_bytes: bytes, run_ocr: bool = True) -> Dict[str, Any]:
        if self.classifier_model is None:
            classification: Dict[str, Any] = {
                "available": False,
                "message": "Parkinson's handwriting classifier (parkinsons_handwriting_model.keras) is not available.",
            }
        else:
            img_size = int(self.classifier_model.input_shape[1] or 128)
            channels = int(self.classifier_model.input_shape[-1] or 3)
            batch = preprocess_bytes(raw_bytes, img_size=img_size, channels_out=channels)
            prob_pd = float(self.classifier_model(batch, training=False).numpy().reshape(-1)[0])
            prob_pd = max(0.0, min(1.0, prob_pd))
            prob_ctrl = 1.0 - prob_pd
            is_pd = prob_pd >= 0.5
            conf = prob_pd if is_pd else prob_ctrl
            classification = {
                "available": True,
                "label": "Parkinson's Indicator (Experimental)" if is_pd else "Control (Experimental)",
                "raw_class": "Parkinson's" if is_pd else "Control",
                "confidence": round(conf, 4),
                "confidence_pct": round(conf * 100.0, 2),
                "parkinsons_probability_pct": round(prob_pd * 100.0, 2),
                "control_probability_pct": round(prob_ctrl * 100.0, 2),
                "model_name": self.classifier_path.name if self.classifier_path else "parkinsons_handwriting_model.keras",
                "note": "Experimental screening result only — not a confirmed medical diagnosis.",
            }

        if not run_ocr:
            ocr: Dict[str, Any] = {
                "available": self.ocr_model is not None,
                "skipped": True,
                "message": "OCR skipped by request.",
            }
        elif self.ocr_model is None:
            ocr = {
                "available": False,
                "predicted_text": None,
                "message": "Handwriting OCR model (parkinsons_handwriting_ocr.keras) is not available yet.",
            }
        else:
            ocr_size = int(self.ocr_model.input_shape[1] or 128)
            ocr_channels = int(self.ocr_model.input_shape[-1] or 1)
            char_batches = _segment_ocr_batches(raw_bytes, ocr_size)
            if len(char_batches) == 1:
                ocr_batch = char_batches[0][0]
                if ocr_channels == 3:
                    ocr_batch = np.repeat(ocr_batch, 3, axis=-1)
                probs = self.ocr_model(ocr_batch, training=False).numpy()[0]
                top_idx = np.argsort(probs)[::-1][:5]
                candidates = [
                    {
                        "text": self.vocab[int(i)],
                        "confidence_pct": round(float(probs[int(i)]) * 100.0, 2),
                    }
                    for i in top_idx
                ]
                best = candidates[0]
                ocr = {
                    "available": True,
                    "predicted_text": best["text"],
                    "case": "uppercase" if best["text"].isupper() else "lowercase",
                    "confidence_pct": best["confidence_pct"],
                    "top_candidates": candidates,
                    "model_name": self.ocr_path.name if self.ocr_path else "parkinsons_handwriting_ocr.keras",
                    "model_scope": "52-class isolated letter recognizer (A-Z, a-z)",
                }
            else:
                stacked = np.concatenate([b for b, _ in char_batches], axis=0)
                if ocr_channels == 3:
                    stacked = np.repeat(stacked, 3, axis=-1)
                all_probs = self.ocr_model(stacked, training=False).numpy()
                chars_out = []
                confs = []
                per_char_top = []
                for idx_c, (_, sep_before) in enumerate(char_batches):
                    probs = all_probs[idx_c]
                    best_i = int(np.argmax(probs))
                    ch = self.vocab[best_i]
                    conf_c = round(float(probs[best_i]) * 100.0, 2)
                    if sep_before:
                        chars_out.append(sep_before if isinstance(sep_before, str) else " ")
                    chars_out.append(ch)
                    confs.append(conf_c)
                    per_char_top.append({"text": ch, "confidence_pct": conf_c})
                joined_text = "".join(chars_out)
                mean_conf = round(float(np.mean(confs)), 2) if confs else None
                ocr = {
                    "available": True,
                    "predicted_text": joined_text,
                    "case": "mixed" if (any(c.isupper() for c in joined_text) and any(c.islower() for c in joined_text)) else ("uppercase" if joined_text.isupper() else "lowercase"),
                    "confidence_pct": mean_conf,
                    "top_candidates": per_char_top[:5],
                    "model_name": self.ocr_path.name if self.ocr_path else "parkinsons_handwriting_ocr.keras",
                    "model_scope": f"52-class segmented multi-letter recognition ({len(char_batches)} characters)",
                }

        return {
            "success": True,
            "experimental_disclaimer": "Experimental screening result only — not a confirmed medical diagnosis.",
            "classification": classification,
            "ocr": ocr,
        }


def main() -> None:
    classifier_path = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] else None
    ocr_path = sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] else None
    vocab_path = sys.argv[3] if len(sys.argv) > 3 and sys.argv[3] else None

    engine = HandwritingEngine(classifier_path, ocr_path, vocab_path)
    sys.stdout.write(json.dumps({"ready": True}) + "\n")
    sys.stdout.flush()

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
            if req.get("cmd") == "ping":
                resp = {"ok": True}
            else:
                engine.maybe_reload_ocr(req.get("ocr_path"), req.get("vocab_path"))
                raw_bytes = base64.b64decode(req["image_base64"])
                resp = engine.predict(raw_bytes, run_ocr=bool(req.get("run_ocr", True)))
        except Exception as exc:
            resp = {"success": False, "error": str(exc)}
        sys.stdout.write(json.dumps(resp) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
