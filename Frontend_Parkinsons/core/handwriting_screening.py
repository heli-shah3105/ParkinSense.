"""
core/handwriting_screening.py — Dedicated Parkinson's Handwriting Classification & OCR Bridge
=============================================================================================
Integrates the trained Keras models (`parkinsons_handwriting_model.keras` and
`parkinsons_handwriting_ocr.keras`) into the ParkinSense FastAPI backend without
altering existing spiral or TrOCR pipelines.

If TensorFlow is installed in the active Python process, runs inference directly
in-process; otherwise manages a lightweight persistent worker using the local
TensorFlow Python interpreter (e.g. Python 3.10).
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Any, Dict, Optional


APP_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = APP_DIR.parent
WORKER_SCRIPT = Path(__file__).resolve().parent / "tf_handwriting_worker.py"

_LOCK = threading.Lock()
_IN_PROCESS_ENGINE = None
_WORKER_PROC: Optional[subprocess.Popen] = None


def _resolve_file(candidates) -> Optional[Path]:
    for path in candidates:
        if path and Path(path).is_file():
            return Path(path).resolve()
    return None


def get_classifier_model_path() -> Optional[Path]:
    env_path = os.getenv("PARKINSENSE_HANDWRITING_MODEL")
    return _resolve_file([
        Path(env_path) if env_path else None,
        APP_DIR / "models" / "parkinsons_handwriting_model.keras",
        PROJECT_ROOT / "parkinsons_handwriting_model.keras",
    ])


def get_ocr_model_path() -> Optional[Path]:
    env_path = os.getenv("PARKINSENSE_HANDWRITING_OCR_MODEL")
    return _resolve_file([
        Path(env_path) if env_path else None,
        APP_DIR / "models" / "parkinsons_handwriting_ocr.keras",
        PROJECT_ROOT / "parkinsons_handwriting_ocr.keras",
    ])


def get_ocr_vocab_path() -> Optional[Path]:
    return _resolve_file([
        APP_DIR / "models" / "class_names.json",
        PROJECT_ROOT / "handwriting_ocr_results" / "class_names.json",
    ])


def _find_tf_python() -> Optional[str]:
    candidates = []
    env_py = os.getenv("PARKINSENSE_TF_PYTHON")
    if env_py:
        candidates.append(env_py)

    local_py310 = Path.home() / "AppData" / "Local" / "Programs" / "Python" / "Python310" / "python.exe"
    if local_py310.is_file():
        candidates.append(str(local_py310))

    for name in ("python3.10", "python3.11", "python3.12"):
        found = shutil.which(name)
        if found:
            candidates.append(found)

    for exe in candidates:
        if Path(exe).is_file():
            return exe
    return None


def _has_in_process_tf() -> bool:
    try:
        import tensorflow  # noqa: F401
        return True
    except ImportError:
        return False


def get_handwriting_model_status() -> Dict[str, Any]:
    clf_path = get_classifier_model_path()
    ocr_path = get_ocr_model_path()
    tf_available = _has_in_process_tf() or (_find_tf_python() is not None)
    return {
        "tensorflow_available": tf_available,
        "classifier_available": clf_path is not None,
        "classifier_model": clf_path.name if clf_path else None,
        "ocr_available": ocr_path is not None,
        "ocr_model": ocr_path.name if ocr_path else None,
        "experimental_disclaimer": "Experimental screening result only — not a confirmed medical diagnosis.",
    }


def _ensure_worker() -> subprocess.Popen:
    global _WORKER_PROC
    if _WORKER_PROC is not None and _WORKER_PROC.poll() is None:
        return _WORKER_PROC

    tf_python = _find_tf_python()
    if not tf_python:
        raise RuntimeError(
            "TensorFlow runtime not found. Set PARKINSENSE_TF_PYTHON to a Python environment with TensorFlow installed."
        )

    clf_path = get_classifier_model_path()
    ocr_path = get_ocr_model_path()
    vocab_path = get_ocr_vocab_path()

    cmd = [
        tf_python,
        str(WORKER_SCRIPT),
        str(clf_path) if clf_path else "",
        str(ocr_path) if ocr_path else "",
        str(vocab_path) if vocab_path else "",
    ]
    env = os.environ.copy()
    env.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")

    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        bufsize=1,
        env=env,
    )
    ready_line = proc.stdout.readline().strip() if proc.stdout else ""
    if not ready_line:
        err = proc.stderr.read() if proc.stderr else ""
        proc.kill()
        raise RuntimeError(f"Failed to start TensorFlow handwriting worker: {err}")

    ready_payload = json.loads(ready_line)
    if not ready_payload.get("ready"):
        proc.kill()
        raise RuntimeError(f"Unexpected worker handshake: {ready_payload}")

    _WORKER_PROC = proc
    return proc


def warmup_handwriting_models() -> None:
    """Pre-load TensorFlow handwriting models in background so first upload is instant."""
    clf_path = get_classifier_model_path()
    if clf_path is None:
        return
    with _LOCK:
        if _has_in_process_tf():
            global _IN_PROCESS_ENGINE
            from .tf_handwriting_worker import HandwritingEngine
            if _IN_PROCESS_ENGINE is None:
                ocr_path = get_ocr_model_path()
                vocab_path = get_ocr_vocab_path()
                _IN_PROCESS_ENGINE = HandwritingEngine(
                    str(clf_path),
                    str(ocr_path) if ocr_path else None,
                    str(vocab_path) if vocab_path else None,
                )
        else:
            _ensure_worker()


def analyze_handwriting_image(raw_bytes: bytes, run_ocr: bool = True) -> Dict[str, Any]:
    """
    Run Parkinson's handwriting classification and optional handwriting OCR on
    raw uploaded image bytes.
    """
    if not raw_bytes:
        raise ValueError("No handwriting image bytes provided.")

    clf_path = get_classifier_model_path()
    if clf_path is None:
        raise FileNotFoundError(
            "Trained Parkinson's handwriting classifier (parkinsons_handwriting_model.keras) not found."
        )

    ocr_path = get_ocr_model_path()
    vocab_path = get_ocr_vocab_path()

    with _LOCK:
        if _has_in_process_tf():
            global _IN_PROCESS_ENGINE
            from .tf_handwriting_worker import HandwritingEngine

            if _IN_PROCESS_ENGINE is None:
                _IN_PROCESS_ENGINE = HandwritingEngine(
                    str(clf_path),
                    str(ocr_path) if ocr_path else None,
                    str(vocab_path) if vocab_path else None,
                )
            else:
                _IN_PROCESS_ENGINE.maybe_reload_ocr(
                    str(ocr_path) if ocr_path else None,
                    str(vocab_path) if vocab_path else None,
                )
            return _IN_PROCESS_ENGINE.predict(raw_bytes, run_ocr=run_ocr)

        proc = _ensure_worker()
        req = {
            "image_base64": base64.b64encode(raw_bytes).decode("ascii"),
            "run_ocr": bool(run_ocr),
            "ocr_path": str(ocr_path) if ocr_path else None,
            "vocab_path": str(vocab_path) if vocab_path else None,
        }
        assert proc.stdin is not None and proc.stdout is not None
        proc.stdin.write(json.dumps(req) + "\n")
        proc.stdin.flush()
        resp_line = proc.stdout.readline().strip()
        if not resp_line:
            err = proc.stderr.read() if proc.stderr else ""
            proc.kill()
            global _WORKER_PROC
            _WORKER_PROC = None
            raise RuntimeError(f"Handwriting inference worker terminated unexpectedly: {err}")
        resp = json.loads(resp_line)
        if not resp.get("success"):
            raise RuntimeError(resp.get("error", "Unknown handwriting inference error."))
        return resp
