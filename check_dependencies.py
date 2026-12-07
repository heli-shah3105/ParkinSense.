"""
ParkinSense 2.0 — Environment & Dependency Diagnostic Checker
Tests all core and optional libraries with friendly, accurate feedback.
"""
import sys

print("\n" + "=" * 65)
print("PARKINSENSE 2.0 - DEPENDENCY HEALTH CHECK")
print("=" * 65)
print(f"Python:    {sys.version.split()[0]} ({sys.executable})")
print("=" * 65)

# Required for Web Apps
CORE_MODULES = [
    ("fastapi", "FastAPI Web Framework", "fastapi"),
    ("uvicorn", "Uvicorn ASGI Server", "uvicorn"),
    ("streamlit", "Streamlit UI Engine", "streamlit"),
    ("numpy", "NumPy Numerical Computing", "numpy"),
    ("pandas", "Pandas DataFrames", "pandas"),
    ("PIL", "Pillow Image Library", "Pillow"),
]

# Clinical AI & Screening Modules
AI_MODULES = [
    ("torch", "PyTorch Deep Learning", "torch"),
    ("cv2", "OpenCV Vision Processing", "opencv-python-headless"),
    ("soundfile", "SoundFile Audio I/O", "soundfile"),
    ("librosa", "Librosa Acoustic Analysis", "librosa"),
    ("gtts", "Google Text-To-Speech", "gTTS"),
    ("spellchecker", "PySpellChecker Correction", "pyspellchecker"),
    ("easyocr", "EasyOCR Handwriting Engine (Optional)", "easyocr"),
    ("transformers", "Hugging Face Transformers (Optional)", "transformers"),
]

def test_modules(module_list, category_name):
    print(f"\n[{category_name}]")
    missing = []
    for mod_name, label, pip_name in module_list:
        try:
            m = __import__(mod_name)
            ver = getattr(m, "__version__", "loaded")
            print(f"  [OK] {label:<35} (v{ver})")
        except ImportError:
            print(f"  [MISSING] {label:<35} -> pip install {pip_name}")
            missing.append(pip_name)
    return missing

missing_core = test_modules(CORE_MODULES, "Core Web Services (Required)")
missing_ai = test_modules(AI_MODULES, "Clinical AI Engines (Screening & Assistive)")

print("\n" + "=" * 65)
if not missing_core and not missing_ai:
    print("STATUS: ALL DEPENDENCIES OPERATIONAL!")
    print("You are ready to launch ParkinSense 2.0 via:")
    print("    python run.py --all")
elif not missing_core:
    print("STATUS: CORE WEB SERVER CAN RUN.")
    print("Some AI modules are missing. To install all features, run:")
    print(f"    pip install {' '.join(missing_ai)}")
else:
    print("STATUS: MISSING REQUIRED DEPENDENCIES.")
    print("Please install missing packages before starting:")
    print(f"    pip install {' '.join(missing_core + missing_ai)}")
    print("Or:")
    print("    pip install -r requirements.txt")
print("=" * 65 + "\n")
