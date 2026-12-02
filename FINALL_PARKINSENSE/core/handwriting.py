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
from pathlib import Path

try:
    import cv2
except ImportError:
    cv2 = None

try:
    from PIL import Image
except ImportError:
    Image = None

import numpy as np

# --------------------------------------------------------------------------
# 1. Image loading
# --------------------------------------------------------------------------
def load_image(path) -> np.ndarray:
    """Read an image from disk (handles unicode paths on Windows and composites alpha)."""
    if cv2 is not None:
        try:
            data = np.fromfile(str(path), dtype=np.uint8)
            img = cv2.imdecode(data, cv2.IMREAD_UNCHANGED)
            if img is not None:
                if img.ndim == 3 and img.shape[2] == 4:
                    b, g, r, a = cv2.split(img)
                    alpha = a.astype(float) / 255.0
                    white = np.ones_like(b, dtype=float) * 255.0
                    b = (b.astype(float) * alpha + white * (1.0 - alpha)).astype(np.uint8)
                    g = (g.astype(float) * alpha + white * (1.0 - alpha)).astype(np.uint8)
                    r = (r.astype(float) * alpha + white * (1.0 - alpha)).astype(np.uint8)
                    return cv2.merge([b, g, r])
                elif img.ndim == 2:
                    return cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
                return img
        except Exception:
            pass

    if Image is not None:
        pil_img = Image.open(str(path)).convert("RGB")
        # RGB to BGR
        return np.array(pil_img)[:, :, ::-1]

    raise ValueError(f"Could not read image: {path} (Install opencv-python or pillow)")


def load_image_from_bytes(raw: bytes) -> np.ndarray:
    """Read an image from raw bytes, compositing alpha channels onto a clean white canvas."""
    if cv2 is not None:
        try:
            img = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
            if img is not None:
                if img.ndim == 3 and img.shape[2] == 4:
                    b, g, r, a = cv2.split(img)
                    alpha = a.astype(float) / 255.0
                    white = np.ones_like(b, dtype=float) * 255.0
                    b = (b.astype(float) * alpha + white * (1.0 - alpha)).astype(np.uint8)
                    g = (g.astype(float) * alpha + white * (1.0 - alpha)).astype(np.uint8)
                    r = (r.astype(float) * alpha + white * (1.0 - alpha)).astype(np.uint8)
                    return cv2.merge([b, g, r])
                elif img.ndim == 2:
                    return cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
                return img
        except Exception:
            pass

    if Image is not None:
        pil_img = Image.open(io.BytesIO(raw)).convert("RGB")
        return np.array(pil_img)[:, :, ::-1]

    raise ValueError("Could not decode image — is it a valid png/jpg?")


# --------------------------------------------------------------------------
# 2. Preprocessing — gives shaky handwriting its best chance
# --------------------------------------------------------------------------
def preprocess(img_bgr: np.ndarray) -> np.ndarray:
    if cv2 is None:
        if img_bgr.ndim == 3:
            return (0.114 * img_bgr[:, :, 0] + 0.587 * img_bgr[:, :, 1] + 0.299 * img_bgr[:, :, 2]).astype(np.uint8)
        return img_bgr

    h, w = img_bgr.shape[:2]

    # Cap resolution — huge phone photos are slow and add noise
    scale = 2000 / max(h, w)
    if scale < 1:
        img_bgr = cv2.resize(img_bgr, (int(w * scale), int(h * scale)),
                             interpolation=cv2.INTER_AREA)

    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)

    # Check if this is already a high-contrast white canvas drawing
    mean_val = np.mean(gray)
    min_val = np.min(gray)
    if mean_val > 220 and min_val < 100:
        return gray

    # Smooth pen jitter, paper texture, photo grain for scanned photos
    try:
        gray = cv2.fastNlMeansDenoising(gray, h=12)
    except Exception:
        pass

    # Darken faint strokes, flatten bad lighting
    try:
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        gray = clahe.apply(gray)
    except Exception:
        pass

    return gray


# --------------------------------------------------------------------------
# 3. OCR engine (cached — loads once per process)
# --------------------------------------------------------------------------
_READERS = {}

def get_reader(lang_codes, gpu=False):
    key = tuple(sorted(lang_codes))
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
MAX_CHUNK_ASPECT = 8.0


def _get_trocr(model_name="microsoft/trocr-base-handwritten"):
    if model_name not in _TROCR:
        from transformers import TrOCRProcessor, VisionEncoderDecoderModel
        try:
            proc = TrOCRProcessor.from_pretrained(model_name, local_files_only=True)
            model = VisionEncoderDecoderModel.from_pretrained(model_name, local_files_only=True)
        except Exception:
            proc = TrOCRProcessor.from_pretrained(model_name)
            model = VisionEncoderDecoderModel.from_pretrained(model_name)
        model.eval()
        _TROCR[model_name] = (proc, model)
    return _TROCR[model_name]


def _white_background(gray):
    """Otsu binarization: ink -> black, paper -> clean white (kills shadows)."""
    if cv2 is not None:
        _, bw = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        return bw
    thresh = float(np.mean(gray))
    return np.where(gray > thresh, 255, 0).astype(np.uint8)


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
            if (cur[-1]["x1"] - cur[0]["x0"]) / h >= MAX_CHUNK_ASPECT:
                chunks.append((int(cur[0]["x0"]), y0, int(cur[-1]["x1"]), y1))
                cur = [w]
            else:
                cur.append(w)
        if cur:
            chunks.append((int(cur[0]["x0"]), y0, int(cur[-1]["x1"]), y1))
    return chunks


def _split_wide_box(bw_inv, x0, y0, x1, y1, max_aspect=MAX_CHUNK_ASPECT):
    """Split an overly wide line bbox into segments <= max_aspect along low-ink columns."""
    h = max(1, y1 - y0)
    max_w = max(int(h * max_aspect), 64)
    if (x1 - x0) <= max_w:
        return [(x0, y0, x1, y1)]

    col_sum = (bw_inv[y0:y1, x0:x1] > 0).sum(axis=0)
    parts = []
    cur_start = x0
    while (x1 - cur_start) > max_w:
        search_lo = cur_start - x0 + int(max_w * 0.55)
        search_hi = min(x1 - x0, cur_start - x0 + max_w)
        if search_hi <= search_lo + 2:
            split_x = cur_start + max_w
        else:
            rel_idx = int(np.argmin(col_sum[search_lo:search_hi]))
            split_x = x0 + search_lo + rel_idx
        if split_x <= cur_start + 16:
            split_x = min(x1, cur_start + max_w)
        parts.append((cur_start, y0, split_x, y1))
        cur_start = split_x
    if cur_start < x1:
        parts.append((cur_start, y0, x1, y1))
    return parts


def _segment_lines_cv(work):
    """Pure OpenCV/NumPy line & chunk segmenter so TrOCR works without EasyOCR."""
    if work.ndim == 2:
        src = work
    elif cv2 is not None:
        src = cv2.cvtColor(work, cv2.COLOR_BGR2GRAY)
    else:
        src = (0.114 * work[:, :, 0] + 0.587 * work[:, :, 1] + 0.299 * work[:, :, 2]).astype(np.uint8)

    if src.size == 0 or (int(src.max()) - int(src.min())) < 25:
        return []

    if cv2 is not None:
        _, bw_inv = cv2.threshold(src, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
        if np.count_nonzero(bw_inv) > bw_inv.size * 0.55:
            bw_inv = cv2.bitwise_not(bw_inv)
        if np.count_nonzero(bw_inv) < 12:
            return []

        kx = max(14, min(src.shape[1] // 16, 48))
        ky = max(3, min(src.shape[0] // 140, 7))
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (kx, ky))
        dilated = cv2.dilate(bw_inv, kernel, iterations=1)
        contours, _ = cv2.findContours(dilated, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        items = []
        for cnt in contours:
            x, y, bw, bh = cv2.boundingRect(cnt)
            if bw < 6 or bh < 6:
                continue
            if np.count_nonzero(bw_inv[y:y + bh, x:x + bw]) < 8:
                continue
            items.append({
                "x0": x, "x1": x + bw, "y0": y, "y1": y + bh,
                "yc": y + bh / 2.0, "h": float(bh),
            })

        if not items:
            ys, xs = np.where(bw_inv > 0)
            if ys.size < 12:
                return []
            return _split_wide_box(bw_inv, int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)

        med_h = sorted(it["h"] for it in items)[len(items) // 2] or 20.0
        items.sort(key=lambda it: it["yc"])
        lines = [[items[0]]]
        for it in items[1:]:
            if abs(it["yc"] - lines[-1][-1]["yc"]) <= med_h * 0.75:
                lines[-1].append(it)
            else:
                lines.append([it])

        chunks = []
        for ln in lines:
            ln.sort(key=lambda it: it["x0"])
            y0 = int(min(it["y0"] for it in ln))
            y1 = int(max(it["y1"] for it in ln))
            h = max(1.0, y1 - y0)
            cur_x0, cur_x1 = ln[0]["x0"], ln[0]["x1"]
            merged = []
            for box in ln[1:]:
                if (box["x1"] - cur_x0) / h > MAX_CHUNK_ASPECT and (cur_x1 - cur_x0) >= h * 2.0:
                    merged.append((int(cur_x0), y0, int(cur_x1), y1))
                    cur_x0, cur_x1 = box["x0"], box["x1"]
                else:
                    cur_x1 = max(cur_x1, box["x1"])
            merged.append((int(cur_x0), y0, int(cur_x1), y1))
            for bx0, by0, bx1, by1 in merged:
                chunks.extend(_split_wide_box(bw_inv, bx0, by0, bx1, by1))
        return chunks

    thresh = (float(src.min()) + float(src.max())) / 2.0
    bw_inv = np.where(src < thresh, 255, 0).astype(np.uint8)
    if np.count_nonzero(bw_inv) > bw_inv.size * 0.55:
        bw_inv = 255 - bw_inv
    ys, xs = np.where(bw_inv > 0)
    if ys.size < 12:
        return []
    return _split_wide_box(bw_inv, int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)


def _recognize_lines_trocr(work, chunk_boxes,
                           model_name="microsoft/trocr-base-handwritten",
                           num_beams=5, white_bg=True):
    import torch
    proc, model = _get_trocr(model_name)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model.to(device)
    if work.ndim == 2:
        src = work
    elif cv2 is not None:
        src = cv2.cvtColor(work, cv2.COLOR_BGR2GRAY)
    else:
        src = (0.114 * work[:, :, 0] + 0.587 * work[:, :, 1] + 0.299 * work[:, :, 2]).astype(np.uint8)

    out = []
    for (x0, y0, x1, y1) in chunk_boxes:
        pad_y = max(10, int(0.4 * (y1 - y0)))
        pad_x = max(12, int(0.18 * (y1 - y0)))
        ya, yb = max(0, y0 - pad_y), min(src.shape[0], y1 + pad_y)
        xa, xb = max(0, x0 - pad_x), min(src.shape[1], x1 + pad_x)
        crop = src[ya:yb, xa:xb]
        if crop.size == 0 or crop.shape[0] < 6 or crop.shape[1] < 8:
            continue
        if white_bg:
            crop = _white_background(crop)
        if cv2 is not None:
            rgb = cv2.cvtColor(crop, cv2.COLOR_GRAY2RGB)
        else:
            rgb = np.stack([crop, crop, crop], axis=-1)
        px = proc(images=rgb, return_tensors="pt").pixel_values.to(device)
        with torch.inference_mode():
            gen = model.generate(px, num_beams=num_beams, max_new_tokens=128,
                                 return_dict_in_generate=True, output_scores=True)
        text = proc.batch_decode(gen.sequences, skip_special_tokens=True)[0].strip()
        conf = 0.5
        if getattr(gen, "sequences_scores", None) is not None:
            raw = float(torch.exp(gen.sequences_scores[0]))
            conf = min(0.98, max(0.05, raw ** 0.4))
        if text:
            out.append(([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], text, conf))
    return out


def postprocess_text(text, enabled=True):
    """Dictionary-based spelling fix for OCR slips (e.g. 'writng' -> 'writing')."""
    if not enabled or not text.strip():
        return text
    try:
        from spellchecker import SpellChecker
    except ImportError:
        return text
    spell = SpellChecker()
    fixed_lines = []
    for line in text.splitlines():
        out = []
        for w in line.split():
            core = "".join(ch for ch in w if ch.isalpha())
            if len(core) >= 3 and core.lower() not in spell:
                c = spell.correction(core)
                if c and core[0].isupper():
                    c = c[0].upper() + c[1:]
                if c:
                    w = w.replace(core, c)
            out.append(w)
        fixed_lines.append(" ".join(out))
    return "\n".join(fixed_lines)


def confidence_from_results(results) -> float:
    """Average confidence across OCR results, weighted by text length."""
    if not results:
        return 0.0
    total_chars = sum(len(text) for _, text, _ in results) or 1
    weighted = sum(conf * len(text) for _, text, conf in results)
    return weighted / total_chars


def _should_retry_with_validator(primary_text: str, primary_conf: float, min_confidence: float) -> bool:
    text = (primary_text or "").strip()
    short_text = len(text) < 20 or len(text.split()) < 3
    return not text or short_text or primary_conf < min_confidence


def analyze_with_validation(img_bgr, raw_bytes=None, languages=("en",), enhance=True,
                           gpu=False, validator="easyocr", min_confidence=0.72,
                           trocr_model="microsoft/trocr-base-handwritten",
                           num_beams=5, white_bg=True, spell_correct=True,
                           gemini_api_key=None):
    """TrOCR primary, secondary validator fallback when the confidence is low or the transcript is incomplete."""
    primary_work, primary_results, primary_text = analyze(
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
        return primary_work, primary_results, primary_text, "trocr", primary_conf

    validator_name = (validator or "easyocr").lower()
    if validator_name == "easyocr":
        val_work, val_results, val_text = analyze(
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
        return (val_work, val_results, chosen, "easyocr", val_conf) if len((val_text or "").strip()) >= len((primary_text or "").strip()) else (primary_work, primary_results, primary_text, "trocr", primary_conf)

    if validator_name == "gemini":
        if raw_bytes is None:
            raise ValueError("Gemini validation needs the original raw image bytes.")
        try:
            from .handwriting_cloud import read_handwriting_bytes
        except ImportError:
            from handwriting_cloud import read_handwriting_bytes
        mime = "image/jpeg"
        val_text = read_handwriting_bytes(raw_bytes, mime=mime, api_key=gemini_api_key)
        chosen = val_text if len((val_text or "").strip()) >= len((primary_text or "").strip()) else primary_text
        return primary_work, primary_results, chosen, "gemini", primary_conf

    return primary_work, primary_results, primary_text, "trocr", primary_conf


def analyze(img_bgr, languages=("en",), enhance=True, gpu=False,
            engine="easyocr", trocr_model="microsoft/trocr-base-handwritten",
            num_beams=5, white_bg=True, spell_correct=True):
    """Run the full OCR pipeline on an image array with dual-pass thresholding & resilient fallback."""
    if enhance:
        work = preprocess(img_bgr)
    elif cv2 is not None:
        work = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    else:
        work = (0.114 * img_bgr[:, :, 0] + 0.587 * img_bgr[:, :, 1] + 0.299 * img_bgr[:, :, 2]).astype(np.uint8) if img_bgr.ndim == 3 else img_bgr

    detections = []
    reader_err = None
    try:
        reader = get_reader(languages, gpu=gpu)
        # Pass 1: detect text
        detections = reader.readtext(work, detail=1, paragraph=False)
        # Pass 2: if no text found, try Otsu thresholding
        if not detections:
            binary = _white_background(work)
            detections = reader.readtext(binary, detail=1, paragraph=False)
            if detections:
                work = binary
    except Exception as e:
        reader_err = e

    if engine == "trocr" and len(languages) == 1 and languages[0] == "en":
        trocr_err = None
        try:
            chunks = _group_chunks(detections) if detections else []
            if not chunks:
                chunks = _segment_lines_cv(work)
                if not chunks:
                    binary = _white_background(work)
                    chunks = _segment_lines_cv(binary)
                    if chunks:
                        work = binary
            if not chunks:
                return work, [], ""
            results = _recognize_lines_trocr(work, chunks, trocr_model, num_beams, white_bg)
            trocr_text = postprocess_text("\n".join(t for _, t, _ in results), spell_correct)
            if trocr_text.strip() or not detections:
                return work, results, trocr_text
        except Exception as e:
            trocr_err = e
            if not detections:
                raise RuntimeError(f"TrOCR failed ({trocr_err})" + (f"; EasyOCR unavailable ({reader_err})" if reader_err else "")) from e

    if reader_err is not None and not detections:
        raise RuntimeError(f"EasyOCR unavailable: {reader_err}") from reader_err

    results = detections
    text = _detections_to_text(detections)
    text = postprocess_text(text, spell_correct)
    return work, results, text


# --------------------------------------------------------------------------
# 5. ★ Public glue-code functions for the lead
# --------------------------------------------------------------------------
def read_handwriting(image_path, languages=("en",), enhance=True, gpu=False,
                    engine="easyocr", trocr_model="microsoft/trocr-base-handwritten",
                    num_beams=5, white_bg=True, spell_correct=True) -> str:
    """★ Path in → full transcript string out."""
    img = load_image(image_path)
    return analyze(img, languages, enhance, gpu,
                   engine=engine, trocr_model=trocr_model,
                   num_beams=num_beams, white_bg=white_bg,
                   spell_correct=spell_correct)[2]


def read_handwriting_bytes(raw_bytes, languages=("en",), enhance=True, gpu=False,
                          engine="easyocr", trocr_model="microsoft/trocr-base-handwritten",
                          num_beams=5, white_bg=True, spell_correct=True) -> str:
    """★ Raw file bytes in → full transcript string out."""
    img = load_image_from_bytes(raw_bytes)
    return analyze(img, languages, enhance, gpu,
                   engine=engine, trocr_model=trocr_model,
                   num_beams=num_beams, white_bg=white_bg,
                   spell_correct=spell_correct)[2]


def read_handwriting_detailed(raw_bytes, languages=("en",), enhance=True, gpu=False,
                            engine="trocr", trocr_model="microsoft/trocr-base-handwritten",
                            num_beams=5, white_bg=True, spell_correct=True):
    """Returns (transcript, [(bbox, text, conf), ...]) — used by the UI."""
    img = load_image_from_bytes(raw_bytes)
    _, results, text = analyze(img, languages, enhance, gpu,
                              engine=engine, trocr_model=trocr_model,
                              num_beams=num_beams, white_bg=white_bg,
                              spell_correct=spell_correct)
    return text, results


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