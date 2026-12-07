"""
app.py — ParkinSense 2.0 Unified Web Application & REST API
===========================================================
Serves:
1. Animated Interactive Landing Page (Waveform / Cursive Hello)
2. Comprehensive Assistive Care Dashboard (Speak, Write, Spiral, Reports, History, Progress)
3. Production AI Models & Algorithms:
   - Deep CNN Spiral Parkinson's Screening (models/spiral_model.pt)
   - Librosa Voice Acoustic Biomarkers (Jitter, Shimmer, HNR, F0)
   - Handwriting OCR & Post-Processing (EasyOCR, TrOCR)
   - English Text-To-Speech (gTTS)
   - SQLite Persistence Layer (data/parkinsense.db)
"""

import io
import os
import json
import base64
import asyncio
import threading
from pathlib import Path
from typing import Optional, Dict, Any

from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Body
from fastapi.responses import HTMLResponse, StreamingResponse, JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

import core

BASE_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = (BASE_DIR / "frontend") if (BASE_DIR / "frontend" / "landing_page").exists() else BASE_DIR
SAMPLE_DATA_DIR = (BASE_DIR / "sample_data") if (BASE_DIR / "sample_data").exists() else (BASE_DIR.parent / "sample_data")

# Initialize SQLite database schema & seeds on startup
core.init_db()

app = FastAPI(
    title="ParkinSense 2.0",
    description="Unified Screening, Communication, and Progress-Tracking Platform for Parkinson's Patients",
    version="2.0.0"
)


@app.on_event("startup")
def _prewarm_speech_adapter():
    def _warm_tf_and_spiral():
        try:
            core.handwriting_screening.warmup_handwriting_models()
        except Exception:
            pass
        try:
            core.spiral.get_spiral_model()
        except Exception:
            pass

    def _warm_ocr_and_speech():
        try:
            from core.handwriting import _get_trocr, get_reader
            _get_trocr()
            get_reader(("en",), gpu=False)
        except Exception:
            pass
        try:
            core.speech.prewarm_speech_models()
        except Exception:
            pass

    threading.Thread(target=_warm_tf_and_spiral, daemon=True).start()
    threading.Thread(target=_warm_ocr_and_speech, daemon=True).start()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# -----------------------------------------------------------------------------
# Request Models
# -----------------------------------------------------------------------------
class Base64Payload(BaseModel):
    image_base64: Optional[str] = None
    audio_base64: Optional[str] = None
    engine: Optional[str] = "trocr"
    lang: Optional[str] = "en"


class TTSPayload(BaseModel):
    text: str
    lang: Optional[str] = "en"


class SampleTranscribePayload(BaseModel):
    audio_path: str
    speaker_id: Optional[str] = None
    use_lexicon: bool = True


class ActivityPayload(BaseModel):
    type: str
    title: str
    snippet: str
    result_label: Optional[str] = None
    confidence: Optional[float] = None
    metrics: Optional[Dict[str, Any]] = None
    translation: Optional[str] = None
    target_lang: Optional[str] = None


# -----------------------------------------------------------------------------
# 1. API: Screening — Motor Spiral Drawing Test (CNN Model)
# -----------------------------------------------------------------------------
@app.post("/api/screen/spiral")
async def screen_spiral(
    file: Optional[UploadFile] = File(None),
    image_base64: Optional[str] = Form(None),
    trajectory_json: Optional[str] = Form(None),
):
    """
    Evaluates Archimedean spiral or wave drawing using the trained PyTorch CNN
    and biomechanical trajectory metrics.
    """
    raw_bytes = None
    if file is not None:
        raw_bytes = await file.read()
    elif image_base64:
        # Strip data URL prefix if present (e.g. data:image/png;base64,...)
        if "," in image_base64:
            image_base64 = image_base64.split(",", 1)[1]
        raw_bytes = base64.b64decode(image_base64)

    if not raw_bytes:
        raise HTTPException(status_code=400, detail="No image file or base64 data provided.")

    try:
        trajectory = json.loads(trajectory_json) if trajectory_json else None
        label, confidence, metrics = core.detect_spiral_drawing(raw_bytes, trajectory=trajectory)
        return {
            "success": True,
            "label": "Parkinson's Indicator" if label == "Parkinson" else label,
            "confidence": confidence,
            "confidence_pct": round(confidence * 100, 1),
            "confidence_note": (
                "Calibrated score combining the CNN with measured drawing irregularity "
                "(tremor, smoothness, spacing); screening support only, not a diagnosis."
            ),
            "metrics": metrics,
        }
    except json.JSONDecodeError as e:
        raise HTTPException(status_code=400, detail="trajectory_json must contain valid JSON.") from e
    except ValueError as e:
        raise HTTPException(status_code=422, detail=f"Could not analyse the drawing: {str(e)}") from e
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Spiral assessment error: {str(e)}")


# -----------------------------------------------------------------------------
# 1B. API: Screening — Handwriting Classification & Dedicated OCR
# -----------------------------------------------------------------------------
@app.get("/api/screen/handwriting/status")
async def handwriting_screening_status():
    """Report availability of the trained handwriting classification and OCR models."""
    return {"success": True, **core.get_handwriting_model_status()}


@app.post("/api/screen/handwriting")
async def screen_handwriting(
    file: Optional[UploadFile] = File(None),
    image_base64: Optional[str] = Form(None),
    run_ocr: bool = Form(True),
):
    """
    Runs experimental Parkinson's handwriting classification (`parkinsons_handwriting_model.keras`)
    and, when available, separate character recognition (`parkinsons_handwriting_ocr.keras`).
    """
    raw_bytes = None
    if file is not None:
        raw_bytes = await file.read()
    elif image_base64:
        if "," in image_base64:
            image_base64 = image_base64.split(",", 1)[1]
        raw_bytes = base64.b64decode(image_base64)

    if not raw_bytes:
        raise HTTPException(status_code=400, detail="No handwriting image file or base64 data provided.")

    try:
        return await asyncio.to_thread(core.analyze_handwriting_image, raw_bytes, run_ocr=run_ocr)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Handwriting screening error: {str(exc)}") from exc


# -----------------------------------------------------------------------------
# 2. API: Screening — Speech Acoustic Dysphonia Test (Librosa)
# -----------------------------------------------------------------------------
@app.post("/api/screen/voice")
async def screen_voice(
    file: Optional[UploadFile] = File(None),
    audio_base64: Optional[str] = Form(None)
):
    """
    Extracts clinical voice biomarkers (jitter, shimmer, HNR, F0 variation)
    and predicts Parkinson's dysphonia risk.
    """
    raw_bytes = None
    if file is not None:
        raw_bytes = await file.read()
    elif audio_base64:
        if "," in audio_base64:
            audio_base64 = audio_base64.split(",", 1)[1]
        raw_bytes = base64.b64decode(audio_base64)

    if not raw_bytes:
        raise HTTPException(status_code=400, detail="No audio file or base64 data provided.")

    try:
        label, confidence, metrics = await run_in_threadpool(core.detect_speech_parkinsons, raw_bytes)
        return {
            "success": True,
            "label": label,
            "confidence": confidence,
            "confidence_pct": round(confidence * 100, 1),
            "metrics": metrics
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Voice screening error: {str(e)}")


# -----------------------------------------------------------------------------
# 3. API: Communicate — Speech-to-Text Transcription (Wav2Vec2 + LoRA Adapters)
# -----------------------------------------------------------------------------
@app.get("/api/speech/adapters")
async def list_speech_adapters():
    return core.speech.get_available_speech_adapters()


@app.get("/api/speech/samples")
async def list_speech_samples():
    return {"samples": core.speech.get_sample_speech_audios()}


@app.get("/api/speech/audio")
async def stream_speech_sample(path: str):
    resolved = core.speech.resolve_speech_audio_path(path)
    if resolved and os.path.exists(resolved):
        return FileResponse(resolved, media_type="audio/wav")
    raise HTTPException(status_code=404, detail="Audio file not found.")


@app.post("/api/speech/transcribe_sample")
async def transcribe_speech_sample(payload: SampleTranscribePayload):
    resolved = core.speech.resolve_speech_audio_path(payload.audio_path)
    if not resolved or not os.path.exists(resolved):
        raise HTTPException(status_code=400, detail="Invalid sample audio path.")

    res = await run_in_threadpool(
        core.speech.transcribe_audio_detailed,
        resolved,
        payload.speaker_id or None,
        payload.use_lexicon,
    )
    return {"success": True, "text": res["transcription"], **res}


@app.post("/api/transcribe/speech")
async def transcribe_speech(
    file: Optional[UploadFile] = File(None),
    audio_base64: Optional[str] = Form(None),
    speaker_id: Optional[str] = Form(None),
    use_lexicon: bool = Form(True),
    lang: str = Form("en")
):
    raw_bytes = None
    filename = None
    if file is not None:
        raw_bytes = await file.read()
        filename = file.filename
    elif audio_base64:
        if "," in audio_base64:
            audio_base64 = audio_base64.split(",", 1)[1]
        raw_bytes = base64.b64decode(audio_base64)

    if not raw_bytes:
        return {"success": False, "text": "", "transcription": "", "error": "No audio bytes provided."}

    res = await run_in_threadpool(
        core.speech.transcribe_audio_detailed,
        raw_bytes,
        speaker_id or None,
        use_lexicon,
        filename,
    )
    return {"success": True, "text": res["transcription"], **res}


# -----------------------------------------------------------------------------
# 4. API: Communicate — Handwriting OCR
# -----------------------------------------------------------------------------
@app.post("/api/ocr/handwriting")
async def ocr_handwriting(
    file: Optional[UploadFile] = File(None),
    image_base64: Optional[str] = Form(None),
    engine: str = Form("trocr"),
    lang: str = Form("en")
):
    raw_bytes = None
    if file is not None:
        raw_bytes = await file.read()
    elif image_base64:
        if "," in image_base64:
            image_base64 = image_base64.split(",", 1)[1]
        raw_bytes = base64.b64decode(image_base64)

    if not raw_bytes:
        raise HTTPException(status_code=400, detail="No handwriting image provided.")

    try:
        if engine == "gemini" and os.getenv("PARKINSENSE_ENABLE_GEMINI_OCR", "").strip().lower() not in ("1", "true", "yes"):
            raise HTTPException(status_code=403, detail="Gemini OCR is disabled. Set PARKINSENSE_ENABLE_GEMINI_OCR=1 to opt in.")
        if engine == "gemini":
            from core.handwriting_cloud import read_handwriting_bytes
            mime = file.content_type if file and file.content_type else "image/jpeg"
            text = read_handwriting_bytes(raw_bytes, mime=mime)
            return {"success": True, "text": text, "engine": "Gemini (opt-in cloud)", "confidence_pct": None}
        langs = (lang,) if lang else ("en",)
        from core.handwriting import read_handwriting_detailed
        text, _, actual_engine, confidence_pct = await asyncio.to_thread(
            read_handwriting_detailed,
            raw_bytes,
            languages=langs if engine == "easyocr" else ("en",),
            engine="easyocr" if engine == "easyocr" else "trocr",
        )
        return {
            "success": True,
            "text": text,
            "engine": actual_engine,
            "confidence_pct": confidence_pct,
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Handwriting OCR failed: {str(e)}") from e


# -----------------------------------------------------------------------------
# 5. API: Communicate — Text-to-Speech (gTTS)
# -----------------------------------------------------------------------------
@app.post("/api/tts")
async def generate_speech(payload: TTSPayload):
    try:
        mp3_bytes = core.text_to_speech_bytes(payload.text, lang="en")
        return StreamingResponse(io.BytesIO(mp3_bytes), media_type="audio/mpeg")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"TTS error: {str(e)}")


# -----------------------------------------------------------------------------
# 6. API: Track — SQLite Sessions, History, Progress, Reminders, Profile
# -----------------------------------------------------------------------------
@app.get("/api/history")
async def get_history(limit: int = 50):
    activities = core.get_activities(limit=limit)
    return {"success": True, "activities": activities}


@app.post("/api/history")
async def add_history(payload: ActivityPayload):
    saved = core.save_activity(
        activity_type=payload.type,
        title=payload.title,
        snippet=payload.snippet,
        result_label=payload.result_label,
        confidence=payload.confidence,
        metrics=payload.metrics,
        translation=payload.translation,
        target_lang=payload.target_lang
    )
    return {"success": True, "activity": saved}


@app.delete("/api/history/{act_id}")
async def remove_history(act_id: str):
    ok = core.delete_activity(act_id)
    return {"success": ok}


@app.get("/api/progress")
async def get_progress():
    trends = core.get_progress_trends()
    return {"success": True, "trends": trends}


@app.get("/api/profile")
async def get_profile():
    prof = core.get_patient_profile()
    return {"success": True, "patient": prof}


@app.get("/api/reminders")
async def list_reminders():
    rems = core.get_reminders()
    return {"success": True, "reminders": rems}


@app.post("/api/reminders/{rem_id}/toggle")
async def toggle_rem(rem_id: int):
    ok = core.toggle_reminder(rem_id)
    return {"success": ok}


@app.get("/api/sample_images/{filename}")
async def get_sample_image(filename: str):
    path = SAMPLE_DATA_DIR / filename
    if path.exists():
        return FileResponse(path)
    raise HTTPException(status_code=404, detail="Sample image not found")


# -----------------------------------------------------------------------------
# 8. Static Web App Mounts & HTML Views
# -----------------------------------------------------------------------------
# Mount static directories
app.mount("/landing_page", StaticFiles(directory=str(FRONTEND_DIR / "landing_page"), html=True), name="landing_page")
app.mount("/dashboard", StaticFiles(directory=str(FRONTEND_DIR / "dashboard"), html=True), name="dashboard")
if SAMPLE_DATA_DIR.exists():
    app.mount("/sample_data", StaticFiles(directory=str(SAMPLE_DATA_DIR)), name="sample_data")


@app.get("/style.css")
async def get_root_style():
    style_path = FRONTEND_DIR / "style.css"
    if style_path.exists():
        return FileResponse(style_path, media_type="text/css")
    raise HTTPException(status_code=404, detail="style.css not found")


@app.get("/app.js")
async def get_root_app_js():
    js_path = FRONTEND_DIR / "app.js"
    if js_path.exists():
        return FileResponse(js_path, media_type="application/javascript")
    raise HTTPException(status_code=404, detail="app.js not found")


@app.get("/")
@app.get("/index.html")
async def root():
    """Serves the unified ParkinSense combined landing & care suite application."""
    main_index = FRONTEND_DIR / "index.html"
    if main_index.exists():
        return FileResponse(main_index)
    landing_index = FRONTEND_DIR / "landing_page" / "index.html"
    if landing_index.exists():
        return FileResponse(landing_index)
    return HTMLResponse("<h1>ParkinSense 2.0 Running</h1><p><a href='/dashboard/index.html'>Go to Dashboard</a></p>")


@app.get("/health")
async def health():
    return {"status": "ok", "platform": "ParkinSense 2.0", "engine": "PyTorch + Librosa + EasyOCR"}
