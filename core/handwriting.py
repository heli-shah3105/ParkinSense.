"""
handwriting.py — ParkinSense 2.0 (Member B) core module
=======================================================
Image in → text out → audio out. No Streamlit here, so app.py,
Colab notebooks, and test scripts can import it directly.

Glue-code functions (the signatures the lead's app.py will call):
    read_handwriting(image_path, languages=("en",), enhance=True) -> str
    read_handwriting_bytes(raw_bytes, languages=("en",), enhance=True) -> str
    text_to_speech_bytes(text, lang="en") -> bytes   # mp3 audio
    cer(reference_text, hypothesis_text) -> float    # Weeks 9–10 metric
"""

import io
import os
import threading
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

# --------------------------------------------------------------------------
# 1. Image loading
# --------------------------------------------------------------------------
def load_image(path) -> np.ndarray:
    """Read an image from disk (handles unicode paths on Windows and composites alpha)."""
    data = np.fromfile(str(path), dtype=np.uint8)
    img = cv2.imdecode(data, cv2.IMREAD_UNCHANGED)
    if img is None:
        raise ValueError(f"Could not read image: {path}")
    if img.ndim == 3 and img.shape[2] == 4:
        b, g, r, a = cv2.split(img)
        alpha = a.astype(float) / 255.0
        white = np.ones_like(b, dtype=float) * 255.0
        b = (b.astype(float) * alpha + white * (1.0 - alpha)).astype(np.uint8)
        g = (g.astype(float) * alpha + white * (1.0 - alpha)).astype(np.uint8)
        r = (r.astype(float) * alpha + white * (1.0 - alpha)).astype(np.uint8)
        img = cv2.merge([b, g, r])
    elif img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    return img


def load_image_from_bytes(raw: bytes) -> np.ndarray:
    """Read an image from raw bytes, compositing alpha channels onto a clean white canvas."""
    img = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
    if img is None:
        raise ValueError("Could not decode image — is it a valid png/jpg?")
    if img.ndim == 3 and img.shape[2] == 4:
        b, g, r, a = cv2.split(img)
        alpha = a.astype(float) / 255.0
        white = np.ones_like(b, dtype=float) * 255.0
        b = (b.astype(float) * alpha + white * (1.0 - alpha)).astype(np.uint8)
        g = (g.astype(float) * alpha + white * (1.0 - alpha)).astype(np.uint8)
        r = (r.astype(float) * alpha + white * (1.0 - alpha)).astype(np.uint8)
        img = cv2.merge([b, g, r])
    elif img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    return img


# --------------------------------------------------------------------------
# 2. Preprocessing — gives shaky handwriting its best chance
# --------------------------------------------------------------------------
def _suppress_ruled_lines(norm: np.ndarray) -> np.ndarray:
    """Attenuate horizontal notebook ruled lines without breaking crossing pen ink."""
    if norm.shape[0] < 24 or norm.shape[1] < 80:
        return norm
    inv = np.clip(250 - norm.astype(np.int16), 0, 255).astype(np.uint8)
    hk = cv2.getStructuringElement(cv2.MORPH_RECT, (max(70, norm.shape[1] // 4), 1))
    ruled = cv2.morphologyEx(inv, cv2.MORPH_OPEN, hk)
    if np.max(ruled) <= 12:
        return norm
    mask_line = ruled > 12
    above = np.roll(norm, 3, axis=0)
    below = np.roll(norm, -3, axis=0)
    # Only lighten pixels where paper is bright immediately above and below the rule
    pure_rule = mask_line & (above > 210) & (below > 210)
    out = norm.copy()
    out[pure_rule] = np.maximum(out[pure_rule], 246)
    return out


def preprocess(img_bgr: np.ndarray) -> np.ndarray:
    h, w = img_bgr.shape[:2]

    # Upscale small/low-res crops slightly for crisp glyph edges; cap huge phone photos
    max_dim = max(h, w)
    if max_dim < 900:
        scale = min(2.5, 900 / max_dim)
        img_bgr = cv2.resize(img_bgr, (int(w * scale), int(h * scale)),
                             interpolation=cv2.INTER_CUBIC)
    elif max_dim > 1600:
        scale = 1600 / max_dim
        img_bgr = cv2.resize(img_bgr, (int(w * scale), int(h * scale)),
                             interpolation=cv2.INTER_AREA)

    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)

    # Preserve high-contrast white canvas drawings directly without blurring strokes
    if float(np.mean(gray)) > 225 and float(np.min(gray)) < 100 and float(np.percentile(gray, 25)) > 235:
        return gray

    # Blend luminance with min-channel so blue/colored pen ink stays high-contrast
    min_ch = np.min(img_bgr, axis=2)
    ink_gray = cv2.addWeighted(gray, 0.7, min_ch, 0.3, 0)

    # Illumination normalization flattens uneven camera shadows while keeping strokes sharp
    k = max(25, (min(ink_gray.shape[:2]) // 8) | 1)
    bg = cv2.GaussianBlur(cv2.dilate(ink_gray, np.ones((7, 7), np.uint8)), (k, k), 0)
    norm = np.clip((ink_gray.astype(np.float32) / np.maximum(bg.astype(np.float32), 1.0)) * 252.0, 0, 255).astype(np.uint8)

    norm = _suppress_ruled_lines(norm)

    # Push clean paper pixels to 255 without threshold-shattering thin cursive ink
    paper_thr = min(248.0, float(np.percentile(norm, 80)) - 4.0)
    if paper_thr > 190:
        norm = np.where(norm >= paper_thr, 255, norm).astype(np.uint8)

    return norm


# --------------------------------------------------------------------------
# 3. OCR engine (cached — loads once per process)
# --------------------------------------------------------------------------
_READERS = {}
_READER_LOCK = threading.Lock()

def get_reader(lang_codes, gpu=False):
    key = tuple(sorted(lang_codes))
    if key not in _READERS:
        with _READER_LOCK:
            if key not in _READERS:
                import easyocr  # slow import — only when actually needed
                _READERS[key] = easyocr.Reader(list(key), gpu=gpu)
    return _READERS[key]


# --------------------------------------------------------------------------
# 4. Detection → readable text (group word boxes into lines)
# --------------------------------------------------------------------------
def _detections_to_text(results) -> str:
    items = []
    for bbox, text, conf in results:
        text = text.strip()
        if not text:
            continue
        xs = [p[0] for p in bbox]
        ys = [p[1] for p in bbox]
        items.append({"text": text, "conf": float(conf),
                      "x0": min(xs), "yc": (min(ys) + max(ys)) / 2,
                      "h": max(ys) - min(ys)})
    if not items:
        return ""

    med_h = sorted(it["h"] for it in items)[len(items) // 2] or 20.0
    items.sort(key=lambda it: it["yc"])

    # Split into lines whenever the y-centre jumps ~one text height
    lines = [[items[0]]]
    for it in items[1:]:
        if abs(it["yc"] - lines[-1][-1]["yc"]) <= med_h * 0.8:
            lines[-1].append(it)
        else:
            lines.append([it])

    text_lines = []
    for line in lines:
        line.sort(key=lambda it: it["x0"])          # left → right
        text_lines.append(" ".join(it["text"] for it in line))
    return "\n".join(text_lines)


# --------------------------------------------------------------------------
# 3b. TrOCR engine — EasyOCR finds lines, TrOCR reads them
# --------------------------------------------------------------------------
_TROCR = {}
_TROCR_LOCK = threading.Lock()
MAX_CHUNK_ASPECT = 16.0


def _load_trocr_processor(model_name: str, local_files_only: bool):
    from transformers import AutoImageProcessor, RobertaTokenizer, TrOCRProcessor

    try:
        return TrOCRProcessor.from_pretrained(model_name, local_files_only=local_files_only)
    except ValueError:
        # transformers >= 5.x can raise ValueError via AutoTokenizer fast-converter on Roberta-only TrOCR repos
        img_proc = AutoImageProcessor.from_pretrained(model_name, local_files_only=local_files_only)
        try:
            tok = RobertaTokenizer.from_pretrained(model_name, local_files_only=local_files_only)
        except Exception:
            from transformers import AutoTokenizer
            tok = AutoTokenizer.from_pretrained(
                model_name,
                use_fast=False,
                local_files_only=local_files_only,
            )
        return TrOCRProcessor(image_processor=img_proc, tokenizer=tok)


def _get_trocr(model_name="microsoft/trocr-base-handwritten"):
    if model_name not in _TROCR:
        with _TROCR_LOCK:
            if model_name not in _TROCR:
                from transformers import VisionEncoderDecoderModel
                try:
                    proc = _load_trocr_processor(model_name, local_files_only=True)
                    model = VisionEncoderDecoderModel.from_pretrained(model_name, local_files_only=True)
                except Exception:
                    proc = _load_trocr_processor(model_name, local_files_only=False)
                    model = VisionEncoderDecoderModel.from_pretrained(model_name, local_files_only=False)
                model.eval()
                _TROCR[model_name] = (proc, model)
    return _TROCR[model_name]


def _white_background(gray):
    """Otsu binarization: ink -> black, paper -> clean white (kills shadows)."""
    _, bw = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return bw


def _group_chunks(results):
    """Group EasyOCR word boxes into lines, then split wide lines into
    chunks with aspect ratio <= 8 so TrOCR never sees squashed text."""
    items = []
    for bbox, text, _c in results:
        if not text.strip():
            continue
        xs = [p[0] for p in bbox]
        ys = [p[1] for p in bbox]
        items.append({"x0": min(xs), "x1": max(xs), "y0": min(ys), "y1": max(ys),
                      "yc": (min(ys) + max(ys)) / 2, "h": max(ys) - min(ys)})
    if not items:
        return []
    med_h = sorted(i["h"] for i in items)[len(items) // 2] or 20.0
    items.sort(key=lambda i: i["yc"])
    lines = [[items[0]]]
    for it in items[1:]:
        if abs(it["yc"] - lines[-1][-1]["yc"]) <= med_h * 0.8:
            lines[-1].append(it)
        else:
            lines.append([it])

    chunks = []
    for ln in lines:
        ln.sort(key=lambda i: i["x0"])
        y0 = int(min(i["y0"] for i in ln))
        y1 = int(max(i["y1"] for i in ln))
        h = max(1.0, y1 - y0)
        cur = [ln[0]]
        for w in ln[1:]:
            if (cur[-1]["x1"] - cur[0]["x0"]) / h >= 8.0:
                chunks.append((int(cur[0]["x0"]), y0, int(cur[-1]["x1"]), y1))
                cur = [w]
            else:
                cur.append(w)
        if cur:
            chunks.append((int(cur[0]["x0"]), y0, int(cur[-1]["x1"]), y1))
    return chunks


def _clean_ui_artifacts_for_lines(gray: np.ndarray) -> np.ndarray:
    """Strip full-width edge bars and isolated corner UI badges without touching handwriting."""
    h, w = gray.shape
    if h < 40 or w < 40:
        return gray
    work = gray.copy()
    paper = float(np.percentile(work, 90))
    dark_thr = max(160.0, paper - 40.0)
    for y in range(h):
        if (y < h * 0.10 or y > h * 0.90) and float(np.mean(work[y] < dark_thr)) > 0.60:
            work[y, :] = 255
    ink_mask = (work < max(175.0, paper - 35.0)).astype(np.uint8) * 255
    nlab, labels, stats, _ = cv2.connectedComponentsWithStats(ink_mask)
    for idx in range(1, nlab):
        x, y, cw, ch, area = stats[idx]
        fill = area / max(1, cw * ch)
        corner_bl = (x < w * 0.09 and y > h * 0.58 and cw < 95 and ch < 95 and fill > 0.42 and area > 220)
        corner_br = (x + cw > w * 0.85 and y + ch > h * 0.84 and cw > 35 and ch >= 16 and fill > 0.65 and area > 350)
        if corner_bl or corner_br:
            work[labels == idx] = 255
    return work


def _split_tall_band_valleys(row_counts: np.ndarray, y0: int, y1: int, min_row_px: int):
    """Split a tall ink band only when deep horizontal valleys indicate stacked paragraph lines."""
    if (y1 - y0 + 1) <= 105:
        return [(y0, y1)]
    band = row_counts[y0:y1 + 1]
    peak = int(np.max(band)) if band.size else 0
    if peak < 12:
        return [(y0, y1)]
    valley_thr = max(min_row_px + 1, int(peak * 0.08))
    active = band > valley_thr
    sub_bands = []
    in_b = False
    sy = 0
    g = 0
    for idx, flag in enumerate(active):
        if flag:
            if not in_b:
                sy = idx
                in_b = True
            g = 0
        elif in_b:
            g += 1
            if g > 4:
                sub_bands.append((y0 + sy, y0 + idx - g))
                in_b = False
    if in_b:
        sub_bands.append((y0 + sy, y1))
    valid = [(a, b) for (a, b) in sub_bands if (b - a + 1) >= 12]
    return valid if len(valid) >= 2 else [(y0, y1)]


def _detect_ink_lines(gray: np.ndarray):
    """Fast line detector for light-paper & canvas handwriting using horizontal row projection."""
    if gray.size == 0 or float(np.mean(gray)) <= 200.0 or float(np.min(gray)) >= 130.0:
        return []
    cleaned = _clean_ui_artifacts_for_lines(gray)
    paper = float(np.percentile(cleaned, 90))
    ink = (cleaned < max(175.0, paper - 35.0)).astype(np.uint8)

    row_counts = np.sum(ink, axis=1)
    # Ignore full-width horizontal ruled notebook lines so adjacent lines stay separated
    ruled_mask = row_counts > int(cleaned.shape[1] * 0.72)
    if np.any(ruled_mask):
        row_counts = row_counts.copy()
        row_counts[ruled_mask] = 0

    # Ignore single-pixel JPEG specks between lines while keeping thin strokes
    min_row_px = 3 if cleaned.shape[1] >= 400 else 2
    has_ink = row_counts >= min_row_px
    if not np.any(has_ink):
        has_ink = row_counts > 0
    if not np.any(has_ink):
        return []

    bands = []
    in_band = False
    start_y = 0
    gap = 0
    for y, active in enumerate(has_ink):
        if active:
            if not in_band:
                start_y = y
                in_band = True
            gap = 0
        elif in_band:
            gap += 1
            if gap > 8:
                bands.append((start_y, y - gap))
                in_band = False
    if in_band:
        bands.append((start_y, len(has_ink) - 1))

    expanded_bands = []
    for by0, by1 in bands:
        expanded_bands.extend(_split_tall_band_valleys(row_counts, by0, by1, min_row_px))

    chunks = []
    for y0, y1 in expanded_bands:
        if (y1 - y0 + 1) < 8 or int(np.sum(ink[y0:y1 + 1, :])) < 12:
            continue
        col_ink = np.sum(ink[y0:y1 + 1, :], axis=0)
        xs = np.where(col_ink > 0)[0]
        if len(xs) == 0 or (xs.max() - xs.min() + 1) < 6:
            continue
        x0, x1 = int(xs.min()), int(xs.max())
        line_h = max(14.0, float(y1 - y0))
        if (x1 - x0) / line_h <= MAX_CHUNK_ASPECT:
            chunks.append((x0, y0, x1, y1))
        else:
            max_w = int(line_h * MAX_CHUNK_ASPECT)
            start = 0
            sub_col = col_ink[x0:x1 + 1]
            while start < len(sub_col):
                end = min(len(sub_col), start + max_w)
                if end < len(sub_col):
                    zero_cols = np.where(sub_col[start + max_w // 2:end] == 0)[0]
                    if len(zero_cols):
                        end = start + max_w // 2 + int(zero_cols[-1])
                seg = np.where(sub_col[start:end] > 0)[0]
                if len(seg):
                    chunks.append((x0 + start + int(seg.min()), y0, x0 + start + int(seg.max()), y1))
                start = max(end + 1, start + max_w // 2)
    return chunks


def _recognize_lines_trocr(work, chunk_boxes,
                           model_name="microsoft/trocr-base-handwritten",
                           num_beams=4, white_bg=False):
    import torch
    proc, model = _get_trocr(model_name)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model.to(device)
    src = work if work.ndim == 2 else cv2.cvtColor(work, cv2.COLOR_BGR2GRAY)
    src = _clean_ui_artifacts_for_lines(src)

    effective_beams = num_beams if len(chunk_boxes) <= 4 else 2
    out = []
    for (x0, y0, x1, y1) in chunk_boxes:
        pad_y = max(14, int(0.45 * (y1 - y0)))
        pad_x = max(22, int(0.45 * (y1 - y0)))
        ya, yb = max(0, y0 - pad_y), min(src.shape[0], y1 + pad_y)
        xa, xb = max(0, x0 - pad_x), min(src.shape[1], x1 + pad_x)
        crop = src[ya:yb, xa:xb]
        if crop.size == 0 or crop.shape[0] < 10 or crop.shape[1] < 20:
            continue
        if white_bg:
            crop = _white_background(crop)
        rgb = cv2.cvtColor(crop, cv2.COLOR_GRAY2RGB)
        px = proc(images=rgb, return_tensors="pt").pixel_values.to(device)
        with torch.inference_mode():
            gen = model.generate(px, num_beams=effective_beams, max_new_tokens=64,
                                 return_dict_in_generate=True, output_scores=True)
        text = proc.batch_decode(gen.sequences, skip_special_tokens=True)[0].strip()
        conf = None
        if gen.scores:
            transition_scores = model.compute_transition_scores(
                gen.sequences,
                gen.scores,
                getattr(gen, "beam_indices", None),
                normalize_logits=True,
            )
            generated_tokens = gen.sequences[:, 1:1 + transition_scores.shape[1]]
            valid_tokens = torch.ones_like(generated_tokens, dtype=torch.bool)
            if proc.tokenizer.pad_token_id is not None:
                valid_tokens &= generated_tokens.ne(proc.tokenizer.pad_token_id)
            if valid_tokens.any():
                conf = float(torch.exp(transition_scores[valid_tokens]).mean().item())
        if text:
            out.append(([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], text, conf))
    return out


_SPELL = None
_DOMAIN_ALLOWLIST = {"mins", "hrs", "secs", "tabs", "caps", "meds"}


def _join_chunk_results(results) -> str:
    """Join chunk transcripts, keeping same-row horizontal splits on one line."""
    lines = []
    cur_y = None
    cur_parts = []
    for bbox, text, _ in results:
        part = (text or "").strip()
        if not part:
            continue
        ys = [p[1] for p in bbox]
        yc = (min(ys) + max(ys)) / 2.0
        lh = max(12.0, max(ys) - min(ys))
        if cur_y is None or abs(yc - cur_y) <= lh * 0.65:
            cur_parts.append(part)
            cur_y = yc if cur_y is None else (cur_y + yc) / 2.0
        else:
            lines.append(" ".join(cur_parts))
            cur_parts = [part]
            cur_y = yc
    if cur_parts:
        lines.append(" ".join(cur_parts))
    return "\n".join(lines)


def _normalize_ocr_punctuation(text: str) -> str:
    """Clean tokenizer punctuation spacing and spurious isolated quote artifacts."""
    import re
    cleaned = []
    for line in text.splitlines():
        s = re.sub(r"\s+([.,!?;:])", r"\1", line)
        s = re.sub(r"\s{2,}", " ", s).strip()
        if s.count('"') == 1 and (s.startswith('"') or s.endswith('"')):
            s = s.strip('"').strip()
        if s.count("'") == 1 and (s.startswith("'") or s.endswith("'")):
            s = s.strip("'").strip()
        cleaned.append(s)
    return "\n".join(cleaned)


def postprocess_text(text, enabled=True):
    """Cached, conservative edit-distance-1 spelling fix and punctuation cleanup."""
    if not text.strip():
        return text
    text = _normalize_ocr_punctuation(text)
    if not enabled:
        return text
    global _SPELL
    if _SPELL is None:
        try:
            from spellchecker import SpellChecker
            _SPELL = SpellChecker(distance=1)
        except ImportError:
            return text
    spell = _SPELL
    fixed_lines = []
    for line in text.splitlines():
        out = []
        for w in line.split():
            core = "".join(ch for ch in w if ch.isalpha())
            # Only fix obvious single-char slips on lowercase words >= 4 chars
            if (len(core) >= 4 and not core.isupper()
                    and core.lower() not in _DOMAIN_ALLOWLIST
                    and core.lower() not in spell):
                c = spell.correction(core.lower())
                if c and c != core.lower():
                    if core[0].isupper():
                        c = c[0].upper() + c[1:]
                    w = w.replace(core, c)
            out.append(w)
        fixed_lines.append(" ".join(out))
    return "\n".join(fixed_lines)


def confidence_from_results(results):
    """Average confidence across OCR results, weighted by text length."""
    available = [(text, conf) for _, text, conf in results if conf is not None]
    if not available:
        return None
    total_chars = sum(len(text) for text, _ in available)
    if not total_chars:
        return None
    return sum(conf * len(text) for text, conf in available) / total_chars


def _should_retry_with_validator(primary_text: str, primary_conf: Optional[float], min_confidence: float) -> bool:
    text = (primary_text or "").strip()
    short_text = len(text) < 20 or len(text.split()) < 3
    return not text or short_text or primary_conf is None or primary_conf < min_confidence


def analyze_with_validation(img_bgr, raw_bytes=None, languages=("en",), enhance=True,
                           gpu=False, validator="easyocr", min_confidence=0.72,
                           trocr_model="microsoft/trocr-base-handwritten",
                           num_beams=5, white_bg=True, spell_correct=True,
                           gemini_api_key=None):
    """TrOCR primary, secondary validator fallback when the confidence is low or the transcript is incomplete."""
    primary_work, primary_results, primary_text, primary_engine = analyze(
        img_bgr,
        languages=languages,
        enhance=enhance,
        gpu=gpu,
        engine="trocr",
        trocr_model=trocr_model,
        num_beams=num_beams,
        white_bg=white_bg,
        spell_correct=spell_correct,
    )
    primary_conf = confidence_from_results(primary_results)
    if not _should_retry_with_validator(primary_text, primary_conf, min_confidence):
        return primary_work, primary_results, primary_text, primary_engine, primary_conf

    validator_name = (validator or "easyocr").lower()
    if validator_name == "easyocr":
        val_work, val_results, val_text, val_engine = analyze(
            img_bgr,
            languages=languages,
            enhance=enhance,
            gpu=gpu,
            engine="easyocr",
            trocr_model=trocr_model,
            num_beams=num_beams,
            white_bg=white_bg,
            spell_correct=spell_correct,
        )
        val_conf = confidence_from_results(val_results)
        chosen = val_text if len((val_text or "").strip()) >= len((primary_text or "").strip()) else primary_text
        return (val_work, val_results, chosen, val_engine, val_conf) if len((val_text or "").strip()) >= len((primary_text or "").strip()) else (primary_work, primary_results, primary_text, primary_engine, primary_conf)

    if validator_name == "gemini":
        if os.getenv("PARKINSENSE_ENABLE_GEMINI_OCR", "").strip().lower() not in ("1", "true", "yes"):
            raise RuntimeError("Gemini handwriting processing is disabled; set PARKINSENSE_ENABLE_GEMINI_OCR=1 to opt in.")
        if raw_bytes is None:
            raise ValueError("Gemini validation needs the original raw image bytes.")
        try:
            from .handwriting_cloud import read_handwriting_bytes
        except ImportError:
            from handwriting_cloud import read_handwriting_bytes
        mime = "image/jpeg"
        val_text = read_handwriting_bytes(raw_bytes, mime=mime, api_key=gemini_api_key)
        chosen = val_text if len((val_text or "").strip()) >= len((primary_text or "").strip()) else primary_text
        return primary_work, primary_results, chosen, "gemini", None

    return primary_work, primary_results, primary_text, primary_engine, primary_conf


def analyze(img_bgr, languages=("en",), enhance=True, gpu=False,
            engine="trocr", trocr_model="microsoft/trocr-base-handwritten",
            num_beams=4, white_bg=False, spell_correct=True):
    """Run the full OCR pipeline and return the highest-confidence final result."""
    work = preprocess(img_bgr) if enhance else cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)

    # Instant return for blank white canvases or images with no dark ink strokes
    if work.size == 0 or float(np.min(work)) >= 225.0:
        return work, [], "", ("trocr" if engine == "trocr" else "easyocr")

    mag_ratio = 1.5 if max(work.shape[:2]) < 1000 else 1.0

    if engine == "trocr" and len(languages) == 1 and languages[0] == "en":
        try:
            ink_chunks = _detect_ink_lines(work)
            # If line projection merged a multi-line paragraph into 1 tall block, also compare EasyOCR boxes
            if len(ink_chunks) == 1:
                x0, y0, x1, y1 = ink_chunks[0]
                if (y1 - y0) > 120 and (x1 - x0) / max(1, y1 - y0) < 3.2:
                    det = get_reader(languages, gpu=gpu).readtext(work, detail=1, paragraph=False, mag_ratio=mag_ratio)
                    grouped = _group_chunks(det)
                    if len(grouped) > 1:
                        ink_chunks = grouped
            if ink_chunks:
                results = _recognize_lines_trocr(work, ink_chunks, trocr_model, num_beams, white_bg)
                trocr_text = postprocess_text(_join_chunk_results(results), spell_correct)
                conf = confidence_from_results(results)
                if trocr_text.strip() and (conf is None or conf >= 0.78 or len(ink_chunks) > 5):
                    return work, results, trocr_text, "trocr"
                if trocr_text.strip():
                    # Try binarized pass if grayscale confidence is low and pick higher confidence
                    alt_results = _recognize_lines_trocr(work, ink_chunks, trocr_model, max(2, num_beams), white_bg=True)
                    alt_text = postprocess_text(_join_chunk_results(alt_results), spell_correct)
                    alt_conf = confidence_from_results(alt_results)
                    if alt_text.strip() and (alt_conf or 0.0) > (conf or 0.0):
                        return work, alt_results, alt_text, "trocr"
                    return work, results, trocr_text, "trocr"
        except Exception as exc:
            import sys
            print(f"[OCR] TrOCR ink-line pass fallback: {exc}", file=sys.stderr)

    reader = get_reader(languages, gpu=gpu)

    # Pass 1: detect text
    detections = reader.readtext(work, detail=1, paragraph=False, mag_ratio=mag_ratio)

    # Pass 2: if no text found, try Otsu thresholding
    if not detections:
        _, binary = cv2.threshold(work, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        detections = reader.readtext(binary, detail=1, paragraph=False, mag_ratio=mag_ratio)
        if detections:
            work = binary

    if engine == "trocr" and len(languages) == 1 and languages[0] == "en":
        try:
            chunks = _group_chunks(detections)
            if chunks:
                results = _recognize_lines_trocr(work, chunks, trocr_model, num_beams, white_bg)
                trocr_text = postprocess_text(_join_chunk_results(results), spell_correct)
                if trocr_text.strip():
                    return work, results, trocr_text, "trocr"
        except Exception as exc:
            import sys
            print(f"[OCR] TrOCR EasyOCR-chunk pass fallback: {exc}", file=sys.stderr)

    results = detections
    text = _detections_to_text(detections)
    text = postprocess_text(text, spell_correct)
    return work, results, text, "easyocr"


# --------------------------------------------------------------------------
# 5. ★ Public glue-code functions for the lead
# --------------------------------------------------------------------------
def read_handwriting(image_path, languages=("en",), enhance=True, gpu=False,
                    engine="trocr", trocr_model="microsoft/trocr-base-handwritten",
                    num_beams=4, white_bg=False, spell_correct=True) -> str:
    """★ Path in → full transcript string out."""
    img = load_image(image_path)
    return analyze(img, languages, enhance, gpu,
                   engine=engine, trocr_model=trocr_model,
                   num_beams=num_beams, white_bg=white_bg,
                   spell_correct=spell_correct)[2]


def read_handwriting_bytes(raw_bytes, languages=("en",), enhance=True, gpu=False,
                          engine="trocr", trocr_model="microsoft/trocr-base-handwritten",
                          num_beams=4, white_bg=False, spell_correct=True) -> str:
    """★ Raw file bytes in → full transcript string out."""
    img = load_image_from_bytes(raw_bytes)
    return analyze(img, languages, enhance, gpu,
                   engine=engine, trocr_model=trocr_model,
                   num_beams=num_beams, white_bg=white_bg,
                   spell_correct=spell_correct)[2]


def read_handwriting_detailed(raw_bytes, languages=("en",), enhance=True, gpu=False,
                            engine="trocr", trocr_model="microsoft/trocr-base-handwritten",
                            num_beams=4, white_bg=False, spell_correct=True):
    """Return transcript, detections, actual engine, and available OCR confidence."""
    img = load_image_from_bytes(raw_bytes)
    _, results, text, actual_engine = analyze(img, languages, enhance, gpu,
                                             engine=engine, trocr_model=trocr_model,
                                             num_beams=num_beams, white_bg=white_bg,
                                             spell_correct=spell_correct)
    confidence = confidence_from_results(results)
    return text, results, actual_engine, round(confidence * 100, 2) if confidence is not None else None


# --------------------------------------------------------------------------
# 6. Text-to-speech (gTTS — needs internet; browser voice is the backup)
# --------------------------------------------------------------------------
def text_to_speech_bytes(text: str, lang: str = "en") -> bytes:
    """★ Convert transcript → spoken audio (mp3 bytes)."""
    from gtts import gTTS
    if not text.strip():
        raise ValueError("Nothing to speak.")
    buf = io.BytesIO()
    gTTS(text=text, lang=lang).write_to_fp(buf)
    buf.seek(0)
    return buf.getvalue()


# --------------------------------------------------------------------------
# 7. Evaluation metrics (Weeks 9–10 deliverable)
# --------------------------------------------------------------------------
def _levenshtein(a: str, b: str) -> int:
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def cer(reference: str, hypothesis: str) -> float:
    """Character Error Rate — lower is better."""
    ref = " ".join(reference.split())
    hyp = " ".join(hypothesis.split())
    if not ref:
        return 0.0 if not hyp else 1.0
    return _levenshtein(ref, hyp) / len(ref)


def wer(reference: str, hypothesis: str) -> float:
    """Word Error Rate — lower is better."""
    r, h = reference.split(), hypothesis.split()
    if not r:
        return 0.0 if not h else 1.0
    return _levenshtein(r, h) / len(r)