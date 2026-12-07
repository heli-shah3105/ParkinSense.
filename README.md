# ParkinSense 2.0 🧠
<<<<<<< HEAD
### Unified AI-Driven Screening, Assistive Communication, and Longitudinal Progress-Tracking Platform for Parkinson's Disease

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![PyTorch](https://img.shields.io/badge/PyTorch-2.0%2B-red.svg)](https://pytorch.org/)
[![Wav2Vec2](https://img.shields.io/badge/Acoustic_Model-Wav2Vec2%20%2B%20LoRA-orange.svg)](https://huggingface.co/facebook/wav2vec2-base-960h)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

> **Clinical Notice:** *ParkinSense 2.0 provides clinical decision support and screening assistance for patients, families, and clinicians. It is designed for early biomarker detection and progress tracking.*

---

## 🌟 Architecture & Core Modules

ParkinSense 2.0 combines multimodal clinical AI screening with specialized assistive communication:

```
ParkinSense/
├── FINALL_PARKINSENSE/          # Multimodal Clinical Screening & Patient Dashboard Suite
│   ├── app.py                   # FastAPI REST API & Web Dashboard Server
│   ├── app_streamlit.py         # Streamlit Clinical Companion Application
│   ├── run.py                   # One-Click Unified Launcher
│   ├── requirements.txt         # Core dependencies
│   ├── ParkinSense2.0—FullProjectPlan.pdf # Comprehensive Clinical Architecture Plan
│   ├── core/                    # Screening AI Engines
│   │   ├── spiral.py            # Deep CNN classifier & Archimedean trajectory biomechanics
│   │   ├── speech.py            # Acoustic dysphonia analysis (Jitter, Shimmer, HNR, F0)
│   │   ├── handwriting.py       # Shaky handwriting restoration & TrOCR / EasyOCR pipeline
│   │   ├── database.py          # Persistent SQLite patient database & progress curves
│   │   └── tts.py               # Multilingual Text-to-Speech audio readback
│   └── frontend/                # Interactive Patient & Caregiver UI
│       ├── landing_page/        # Cursive "hello" and audio waveform intro animation
│       └── dashboard/           # Comprehensive Assistive Care Suite Dashboard
│
└── DEMOOOO/                     # VocalAid AI — High-Performance Dysarthric Speech Platform
    ├── app.py                   # Interactive Web Platform (16 kHz Web Audio + Real-Time ASR)
    ├── step6_inference.py       # Wav2Vec2 + LoRA Real-Time Speech Decoder (<1s latency)
    ├── lexicon_decoder.py       # Pure-Python Clinical Lexicon & Dysarthric Phonetic Rescorer
    ├── config.py                # Acoustic configuration & speaker metadata
    ├── step1_build_manifest.py  # Manifest dataset pipeline
    ├── step2_preprocess.py      # Audio standardization & volume normalization
    ├── step3_split_speakers.py  # Clinical speaker train/val/test stratification
    ├── step4_model_setup.py     # LoRA adapter injection for Wav2Vec2
    ├── step5_train.py           # Multi-speaker generalized & personalized training
    ├── benchmark.py             # Accuracy (WER/CER) & clinical pathology benchmark
    └── run_app.bat              # One-click Windows launcher
=======
### Unified Screening, Assistive Communication, and Longitudinal Progress-Tracking Platform for Parkinson's Patients

> **Important Notice:** ParkinSense 2.0 provides research-grade clinical decision support and screening assistance. It is designed to assist patients, families, and clinicians—not to provide an unassisted standalone medical diagnosis.

---

## 🌟 Overview & Key Components

ParkinSense 2.0 brings together three core functional pillars into a unified architecture:

1. **Screen (Biomarker Detection)**:
   - **Motor Spiral & Wave Assessment**: Deep Convolutional Neural Network (PyTorch / Keras) classifying Archimedean spiral and wave drawings (`Healthy` vs `Parkinson's Disease Indicator`) with confidence scoring, trajectory smoothness, micro-tremor amplitude, and line consistency.
   - **Speech Dysphonia Biomarkers**: Acoustic feature extraction using `librosa` and `scipy` measuring Fundamental Frequency ($F_0$), Jitter % (cycle-to-cycle frequency variation), Shimmer % (amplitude perturbation), and Harmonics-to-Noise Ratio (HNR in dB).

2. **Communicate (Assistive Interaction)**:
   - **Handwriting Digitization & OCR**: Enhances shaky and micrographic handwriting using morphological pre-processing (bilateral/fastNlMeans denoising, CLAHE contrast flattening), followed by Microsoft TrOCR / EasyOCR line recognition, dictionary spelling correction, and Character Error Rate (CER) calculation.
   - **Speech-to-Text & Text-to-Speech**: Speech transcription coupled with multi-lingual audio readback (English, Hindi, Marathi, Spanish, French, German) using `gTTS` and offline browser `speechSynthesis`.

3. **Track (Longitudinal Clinical Analytics)**:
   - **Persistent SQLite Storage**: Zero-configuration local database (`data/parkinsense.db`) logging every session, date, score, acoustic metrics, drawing variance, and transcription.
   - **Interactive Progress Curves**: Real-time trend visualizers tracking recovery, medication response, and motor consistency over time.
   - **Caregiver & Doctor Portal**: Multi-patient roster with risk stratification, status badges, and one-click printable clinical summary reports.

---

## 🏗️ Project Architecture

```
FINALL_PARKINSENSE/
├── app.py                     # FastAPI application serving Web Frontend & all REST APIs
├── app_streamlit.py           # Streamlit companion app matching project plan
├── run.py                     # Unified one-click application launcher
├── requirements.txt           # Unified dependency specifications
├── models/
│   ├── spiral_model.pt        # Trained PyTorch CNN weights (converted from parkinson_disease_detection.h5)
│   └── parkinson_disease_detection.h5 # Original HDF5 model
├── core/
│   ├── __init__.py            # Clean unified exports
│   ├── spiral.py              # CNN classifier & Archimedean trajectory biomechanics
│   ├── speech.py              # Acoustic dysphonia analysis (Jitter, Shimmer, HNR, F0)
│   ├── handwriting.py         # Advanced OCR pipeline (EasyOCR / TrOCR / Gemini / SpellCheck)
│   ├── handwriting_cloud.py   # Gemini Cloud transcription fallback
│   ├── database.py            # SQLite session storage, reminders, profile, progress trends
│   └── tts.py                 # Multi-lingual text-to-speech engine
├── frontend/                  # Full-Stack Web Application
│   ├── index.html             # Entry redirect
│   ├── landing_page/          # Cursive "hello" and audio waveform intro animation
│   │   ├── index.html
│   │   ├── style.css
│   │   └── script.js
│   └── dashboard/             # Complete Assistive Care Suite Dashboard
│       ├── index.html
│       ├── style.css
│       └── app.js             # Live REST API client with offline fallback
├── sample_data/               # Preloaded dataset validation samples
│   ├── test_image_healthy.png # Benchmark healthy spiral drawing
│   └── test_image_parkinson.png # Benchmark Parkinson spiral drawing
├── data/
│   └── parkinsense.db         # Persistent SQLite database (auto-generated)
└── tests/
    └── test_integration.py    # Pytest integration test suite
>>>>>>> ca5faa3 (spiral and handwriting updated.)
```

---

<<<<<<< HEAD
## 🔬 Key Capabilities

### 1. Motor Biomarker Screening (Spiral & Wave Drawings)
- **Deep CNN Classification**: Classifies Archimedean spiral and Meander wave drawings (`Healthy` vs `Parkinson's Indicator`).
- **Biomechanical Metrics**: Computes trajectory smoothness, micro-tremor amplitude, and pen-stroke consistency.

### 2. Vocal Dysphonia Analysis
- **Acoustic Profiling**: Extracts Fundamental Frequency ($F_0$), Jitter % (frequency perturbation), Shimmer % (amplitude perturbation), and Harmonics-to-Noise Ratio (HNR in dB) to detect early vocal fold rigidity.

### 3. Assistive Handwriting Digitization
- **Tremor Suppression**: Morphological denoising and contrast adaptive filtering (CLAHE).
- **OCR Engine**: Transcribes micrographic and shaky handwriting into clear digital text using OCR with dictionary correction.

### 4. Real-Time Dysarthric Speech Recognition (VocalAid AI)
- **Acoustic Model**: Meta Wav2Vec2-960h fine-tuned with Low-Rank Adaptation (LoRA rank-16).
- **Dual-Mode Engine**: 
  - *Standard Speech Mode*: Instant (<0.5s) real-time translation for conversational English.
  - *Dysarthric LoRA Mode*: Compensates for severe hypophonia, imprecise consonants, and vowel centralizations.
- **Pure-Python Clinical Decoder**: Phonetic error correction mapping common Parkinsonian distortions (`"cmpter" -> "computer"`, `"bacspas" -> "backspace"`, `"dat" -> "that"`).
- **Speech Pathology Metrics**: Real-time Words-Per-Minute (WPM), pause ratio, and articulation rate.

### 5. Longitudinal Tracking & Caregiver Portal
- **Persistent Storage**: Auto-managed SQLite database (`data/parkinsense.db`).
- **Progress Curves**: Visual trends tracking motor stability and speech clarity over time.

---

## 🚀 Quick Start & Installation

### Prerequisites
- Python 3.10 or 3.11
- Recommended: Conda environment (`conda create -n dysarthric python=3.10`)
- FFmpeg (for audio processing)

### Setup
```bash
git clone https://github.com/heli-shah3105/ParkinSense.git
cd ParkinSense
```

### Running the Applications

#### 1. Launch the Multimodal Screening Suite:
```bash
cd FINALL_PARKINSENSE
pip install -r requirements.txt
python run.py
```
*Or run Streamlit directly:*
```bash
streamlit run app_streamlit.py
```

#### 2. Launch the VocalAid Dysarthric Speech Recognition Platform:
```bash
cd DEMOOOO
pip install -r requirements.txt
run_app.bat
# or: python app.py --port 8080
```
Open **`http://localhost:8080`** in any browser.

---

## 👥 Contributors & Acknowledgements
- Developed for **ParkinSense** multimodal clinical screening and assistive AI.
- Datasets: UASpeech (University of Illinois), TORGO (University of Toronto), Parkinson Spiral Drawings.
- Base Model: `facebook/wav2vec2-base-960h` by Meta AI Research.
=======
## 🚀 Quickstart & How to Run

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Launch the Application

#### Option A: Full-Stack Web Application (Recommended)
```bash
python run.py
```
* Automatically starts the FastAPI server and launches your default browser at `http://localhost:8000`.
* Experience the animated **Waveform & Cursive Hello Landing Page** and click **"ENTER DASHBOARD"** to access the complete Assistive Care Suite!

#### Option B: Streamlit Companion App
```bash
python run.py --streamlit
# or: streamlit run app_streamlit.py
```
* Launches the multi-page Streamlit application on `http://localhost:8501` featuring multi-language switcher (English / Hindi / Marathi), line charts, and interactive tests.

#### Option C: Run Both Simultaneously
```bash
python run.py --all
```

---

## 🔬 Testing the AI Models

You can immediately test the integrated models using the included test data:

1. **Spiral Motor Test**:
   - Navigate to the **Spiral (Parkinson's Detection)** tab in the dashboard.
   - Click **"Sample (Healthy)"** to see the CNN predict **Healthy (93.7% confidence)** with mild tremor and 82% smoothness.
   - Click **"Sample (Parkinson)"** to see the CNN predict **Parkinson's Indicator (99.6% confidence)** with elevated trajectory variance and moderate tremor.
   - You can also draw freely on the Archimedean canvas or upload any custom drawing.

2. **Speech Test**:
   - Tap the microphone in the **Speak** tab to record your voice.
   - The system extracts pitch stability ($F_0$), cycle-to-cycle frequency Jitter %, cycle-to-cycle amplitude Shimmer %, and HNR ratio.
   - Transcribe and click **"Listen (Voice)"** or **"Translate"** to hear spoken translations in Hindi or Marathi.

3. **Handwriting OCR**:
   - In the **Write** tab, draw on screen or click **"Upload Note Image"** / **"Medicine Note Sample"**.
   - Watch the OCR engine convert handwritten notes to searchable digital text with one-click voice read aloud.

---

## 🧪 Running Automated Tests

Run the test suite to verify all modules and REST API endpoints:
```bash
pytest tests/test_integration.py -v
```

---

## 🛡️ Clinical Disclaimer
This software is intended for research, assistive accessibility, and decision-support purposes. It is not approved as a medical device or diagnostic instrument. Any concerning motor or speech symptoms should be evaluated by a qualified neurologist or movement disorders specialist.
>>>>>>> ca5faa3 (spiral and handwriting updated.)
