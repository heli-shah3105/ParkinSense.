"""
core/tts.py — Text to Speech Engine
===================================
Generates spoken audio from text using gTTS (Google Text-to-Speech)
Outputs English audio.
"""

import io
from typing import Optional


def text_to_speech_bytes(text: str, lang: str = "en") -> bytes:
    """
    Converts input text into English MP3 audio bytes.
    """
    from gtts import gTTS

    cleaned = (text or "").strip()
    if not cleaned:
        raise ValueError("Cannot synthesize audio: text is empty.")

    code = "en"
    buf = io.BytesIO()
    tts = gTTS(text=cleaned, lang=code)
    tts.write_to_fp(buf)
    buf.seek(0)
    return buf.getvalue()
