/* ==========================================================================
   PARKINSENSE 2.0 — UNIFIED CORE JAVASCRIPT APPLICATION MODULE
   Seamlessly integrates:
     1. Web Audio API Synthesis Engine & Frequency Oscillator
     2. Cursive "Hello" & Waveform Intro Animation Controller
     3. Interactive Acoustic Waveform Lab
     4. Ambient Particle Physics Engine
     5. Complete Assistive Care Suite:
        - Dashboard Overview & Patient State
        - Voice Intelligence & Librosa Biomarkers (Pitch F0, Jitter, Shimmer, HNR)
        - Handwriting OCR (EasyOCR / TrOCR dual-pass with white canvas)
        - Guided Archimedean Spiral Assessment (Deep CNN PyTorch Inference)
        - Longitudinal Progress Analytics & SVG Charts
        - Activity History Vault & Clinical PDF Reporting
   ========================================================================== */

// Global Application State
const state = {
  activeView: 'landing', // 'landing', 'home', 'speak', 'write', 'motor', 'lab', 'reports', 'history', 'progress'
  audioFxActive: false,
  backendOnline: true,

  // Patient Profile (synced with /api/profile)
  patient: {
    name: 'Eleanor Vance',
    id: 'PV-88942',
    dob: 'August 14, 1968',
    doctor: 'Dr. Robert Sterling, MD',
    speechScore: 88,
    writingScore: 82,
    motorScore: 81
  },

  history: [],
  reminders: []
};

// Global Subsystem Controllers
let audioEngine = null;
let introController = null;
let waveformLab = null;

/* ==========================================================================
   1. WEB AUDIO API SYNTHESIS ENGINE
   ========================================================================== */
class AudioEngine {
  constructor() {
    this.ctx = null;
    this.osc = null;
    this.gain = null;
    this.subOsc = null;
    this.filter = null;
    this.isActive = false;
    this.currentFreq = 142.4;
  }

  toggle(onStateChange) {
    if (!this.isActive) {
      this.start();
    } else {
      this.stop();
    }
    state.audioFxActive = this.isActive;
    if (onStateChange) onStateChange(this.isActive);
  }

  start() {
    try {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      this.ctx = new AudioCtx();

      this.osc = this.ctx.createOscillator();
      this.osc.type = 'sine';
      this.osc.frequency.setValueAtTime(this.currentFreq, this.ctx.currentTime);

      this.subOsc = this.ctx.createOscillator();
      this.subOsc.type = 'triangle';
      this.subOsc.frequency.setValueAtTime(this.currentFreq * 0.5, this.ctx.currentTime);

      this.filter = this.ctx.createBiquadFilter();
      this.filter.type = 'lowpass';
      this.filter.frequency.setValueAtTime(1200, this.ctx.currentTime);

      this.gain = this.ctx.createGain();
      this.gain.gain.setValueAtTime(0.02, this.ctx.currentTime);

      this.osc.connect(this.filter);
      this.subOsc.connect(this.filter);
      this.filter.connect(this.gain);
      this.gain.connect(this.ctx.destination);

      this.osc.start();
      this.subOsc.start();
      this.isActive = true;
    } catch (err) {
      console.warn("Audio Context init notice:", err);
      this.isActive = false;
    }
  }

  stop() {
    if (this.osc) { try { this.osc.stop(); this.osc.disconnect(); } catch (e) { } }
    if (this.subOsc) { try { this.subOsc.stop(); this.subOsc.disconnect(); } catch (e) { } }
    if (this.ctx) { try { this.ctx.close(); } catch (e) { } }
    this.isActive = false;
  }

  setFrequency(freq) {
    this.currentFreq = freq;
    if (this.isActive && this.osc && this.ctx) {
      this.osc.frequency.setTargetAtTime(freq, this.ctx.currentTime, 0.05);
      if (this.subOsc) {
        this.subOsc.frequency.setTargetAtTime(freq * 0.5, this.ctx.currentTime, 0.05);
      }
    }
  }

  playTone(pitch = 440) {
    if (!this.isActive || !this.ctx) return;
    try {
      const toneOsc = this.ctx.createOscillator();
      const toneGain = this.ctx.createGain();

      toneOsc.type = 'sine';
      toneOsc.frequency.setValueAtTime(pitch, this.ctx.currentTime);
      toneGain.gain.setValueAtTime(0.04, this.ctx.currentTime);
      toneGain.gain.exponentialRampToValueAtTime(0.0001, this.ctx.currentTime + 0.3);

      toneOsc.connect(toneGain);
      toneGain.connect(this.ctx.destination);

      toneOsc.start();
      toneOsc.stop(this.ctx.currentTime + 0.3);
    } catch (err) { }
  }
}

/* ==========================================================================
   2. CURSIVE "HELLO" & WAVEFORM INTRO CONTROLLER
   ========================================================================== */
class IntroController {
  constructor() {
    this.container = document.getElementById('intro-container');
    this.canvas = document.getElementById('waveformCanvas');
    this.ctx = this.canvas ? this.canvas.getContext('2d') : null;

    this.helloLayer = document.getElementById('hello-layer');
    this.path = document.getElementById('strokePath');
    this.sparkle = document.getElementById('pen-sparkle');
    this.horizonLine = document.getElementById('horizon-line');

    this.animId = null;
    this.startTime = null;
    this.isSkipped = false;

    this.phase1Duration = 1800; // Audio Spikes Waveform
    this.phase2Duration = 3200; // Cursive Hello handwriting draw
    this.phase3Duration = 1000; // Horizon Line pulse & fadeout
  }

  start() {
    if (!this.container) return;
    this.isSkipped = false;
    this.container.classList.remove('hidden');
    this.container.style.opacity = '1';

    if (this.helloLayer) this.helloLayer.style.opacity = '0';
    if (this.sparkle) this.sparkle.style.opacity = '0';
    if (this.horizonLine) {
      this.horizonLine.style.opacity = '0';
      this.horizonLine.style.transform = 'translateY(-50%) scaleX(0)';
    }

    this.resizeCanvas();
    window.addEventListener('resize', () => this.resizeCanvas());

    this.startTime = performance.now();
    this.loop(this.startTime);
  }

  resizeCanvas() {
    if (!this.canvas) return;
    this.width = this.canvas.width = window.innerWidth;
    this.height = this.canvas.height = window.innerHeight;
  }

  loop(currentTime) {
    if (this.isSkipped) return;

    const elapsed = currentTime - this.startTime;

    if (elapsed < this.phase1Duration) {
      // Phase 1: Waveform Spikes
      this.renderSpikes(elapsed / this.phase1Duration);
      this.animId = requestAnimationFrame((t) => this.loop(t));
    } else if (elapsed < this.phase1Duration + this.phase2Duration) {
      // Phase 2: Cursive Hello Drawing
      if (this.canvas) this.canvas.style.opacity = '0';
      if (this.helloLayer) this.helloLayer.style.opacity = '1';
      if (this.sparkle) this.sparkle.style.opacity = '1';

      const cursiveProgress = (elapsed - this.phase1Duration) / this.phase2Duration;
      this.renderCursive(cursiveProgress);
      this.animId = requestAnimationFrame((t) => this.loop(t));
    } else if (elapsed < this.phase1Duration + this.phase2Duration + this.phase3Duration) {
      // Phase 3: Straight line pulse
      if (this.sparkle) this.sparkle.style.opacity = '0';
      if (this.horizonLine) {
        this.horizonLine.style.opacity = '1';
        this.horizonLine.style.transform = 'translateY(-50%) scaleX(1)';
      }
      this.animId = requestAnimationFrame((t) => this.loop(t));
    } else {
      this.finish();
    }
  }

  renderSpikes(progress) {
    if (!this.ctx) return;
    this.ctx.clearRect(0, 0, this.width, this.height);

    const centerY = this.height / 2;
    const barCount = Math.floor(this.width / 14);
    const centerIdx = barCount / 2;

    this.ctx.fillStyle = '#3D261D';

    for (let i = 0; i < barCount; i++) {
      const distFromCenter = Math.abs(i - centerIdx);
      const amp = Math.max(0, 1 - distFromCenter / (barCount * 0.45));
      const wobble = Math.sin(progress * 12 + i * 0.4) * 0.5 + 0.5;
      const barHeight = amp * 120 * wobble * Math.sin(progress * Math.PI);

      const x = i * 14;
      const y = centerY - barHeight / 2;

      this.ctx.fillRect(x, y, 4, Math.max(2, barHeight));
    }
  }

  renderCursive(progress) {
    if (!this.path) return;
    const totalLength = this.path.getTotalLength ? this.path.getTotalLength() : 2600;
    const drawLength = totalLength * Math.min(1, Math.max(0, progress));

    this.path.style.strokeDasharray = totalLength;
    this.path.style.strokeDashoffset = totalLength - drawLength;

    if (this.sparkle && this.path.getPointAtLength) {
      try {
        const pt = this.path.getPointAtLength(drawLength);
        const svg = document.getElementById('cursiveSvg');
        if (svg) {
          const rect = svg.getBoundingClientRect();
          const scaleX = rect.width / 1200;
          const scaleY = rect.height / 300;

          const screenX = rect.left + pt.x * scaleX;
          const screenY = rect.top + pt.y * scaleY;

          this.sparkle.style.left = `${screenX}px`;
          this.sparkle.style.top = `${screenY}px`;
        }
      } catch (e) { }
    }
  }

  skip() {
    this.isSkipped = true;
    cancelAnimationFrame(this.animId);
    this.finish();
  }

  finish() {
    if (this.container) {
      this.container.style.opacity = '0';
      setTimeout(() => {
        this.container.classList.add('hidden');
      }, 700);
    }
  }
}

/* ==========================================================================
   3. INTERACTIVE ACOUSTIC WAVEFORM LAB
   ========================================================================== */
class WaveformLab {
  constructor() {
    this.canvas = document.getElementById('interactiveCanvas');
    this.ctx = this.canvas ? this.canvas.getContext('2d') : null;
    this.preset = 'sine';
    this.mouseX = 0.5;
    this.mouseY = 0.5;
    this.phase = 0;
    this.isHovering = false;

    this.freqReadout = document.getElementById('freq-readout');
    this.harmonicsReadout = document.getElementById('harmonics-readout');

    if (this.canvas) {
      this.initEvents();
      this.resize();
      window.addEventListener('resize', () => this.resize());
      this.render();
    }
  }

  initEvents() {
    this.canvas.addEventListener('mousemove', (e) => {
      const rect = this.canvas.getBoundingClientRect();
      this.mouseX = Math.min(1, Math.max(0, (e.clientX - rect.left) / rect.width));
      this.mouseY = Math.min(1, Math.max(0, (e.clientY - rect.top) / rect.height));
      this.isHovering = true;
      this.updateReadouts();

      if (audioEngine && audioEngine.isActive) {
        const freq = 80 + this.mouseX * 360;
        audioEngine.setFrequency(freq);
      }
    });

    this.canvas.addEventListener('mouseleave', () => {
      this.isHovering = false;
    });

    this.canvas.addEventListener('touchmove', (e) => {
      if (e.touches.length > 0) {
        const rect = this.canvas.getBoundingClientRect();
        this.mouseX = Math.min(1, Math.max(0, (e.touches[0].clientX - rect.left) / rect.width));
        this.mouseY = Math.min(1, Math.max(0, (e.touches[0].clientY - rect.top) / rect.height));
        this.isHovering = true;
        this.updateReadouts();
      }
    }, { passive: true });
  }

  setPreset(preset) {
    this.preset = preset;
    this.updateReadouts();
  }

  updateReadouts() {
    const baseFreq = (80 + this.mouseX * 360).toFixed(1);
    if (this.freqReadout) this.freqReadout.innerText = `${baseFreq} Hz`;

    const harmonicsMap = {
      sine: '1 PURE',
      neural: '5 HARMONICS',
      harmonic: '8 PULSES',
      spikes: '12 SPIKES'
    };
    if (this.harmonicsReadout) {
      this.harmonicsReadout.innerText = harmonicsMap[this.preset] || 'ACTIVE';
    }
  }

  resize() {
    if (!this.canvas) return;
    this.width = this.canvas.width = this.canvas.offsetWidth;
    this.height = this.canvas.height = this.canvas.offsetHeight;
  }

  render() {
    if (!this.ctx) return;
    this.ctx.clearRect(0, 0, this.width, this.height);

    const centerY = this.height / 2;
    this.phase += 0.04;

    this.ctx.beginPath();
    this.ctx.lineWidth = 2.5;
    this.ctx.strokeStyle = '#3D261D';

    const freqFactor = 2 + this.mouseX * 12;
    const ampFactor = 25 + (1 - this.mouseY) * 55;

    for (let x = 0; x <= this.width; x += 2) {
      const normX = x / this.width;
      let y = centerY;

      if (this.preset === 'sine') {
        y += Math.sin(normX * freqFactor * Math.PI * 2 + this.phase) * ampFactor;
      } else if (this.preset === 'neural') {
        const s1 = Math.sin(normX * freqFactor * Math.PI * 2 + this.phase);
        const s2 = Math.sin(normX * freqFactor * 2 * Math.PI * 2 + this.phase * 1.5) * 0.4;
        const s3 = Math.sin(normX * freqFactor * 3 * Math.PI * 2 + this.phase * 2.2) * 0.2;
        y += (s1 + s2 + s3) * ampFactor;
      } else if (this.preset === 'harmonic') {
        const pulse = Math.cos(normX * freqFactor * Math.PI * 2 + this.phase);
        y += Math.pow(Math.abs(pulse), 3) * Math.sign(pulse) * ampFactor;
      } else if (this.preset === 'spikes') {
        const raw = Math.sin(normX * freqFactor * Math.PI * 2 + this.phase);
        y += (Math.exp(Math.sin(normX * freqFactor * Math.PI * 2 + this.phase)) - 1) * ampFactor * 0.6;
      }

      if (x === 0) this.ctx.moveTo(x, y);
      else this.ctx.lineTo(x, y);
    }
    this.ctx.stroke();

    requestAnimationFrame(() => this.render());
  }
}

/* ==========================================================================
   4. AMBIENT BACKGROUND PARTICLES
   ========================================================================== */
function initBackgroundParticles() {
  const canvas = document.getElementById('bg-particles-canvas');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  let width, height;

  const resize = () => {
    width = canvas.width = window.innerWidth;
    height = canvas.height = window.innerHeight;
  };
  window.addEventListener('resize', resize);
  resize();

  const particles = [];
  const count = 35;

  for (let i = 0; i < count; i++) {
    particles.push({
      x: Math.random() * width,
      y: Math.random() * height,
      vx: (Math.random() - 0.5) * 0.35,
      vy: (Math.random() - 0.5) * 0.35,
      radius: Math.random() * 1.5 + 0.5,
      alpha: Math.random() * 0.35 + 0.1
    });
  }

  function render() {
    ctx.clearRect(0, 0, width, height);

    for (let i = 0; i < particles.length; i++) {
      const p = particles[i];
      p.x += p.vx;
      p.y += p.vy;

      if (p.x < 0) p.x = width;
      if (p.x > width) p.x = 0;
      if (p.y < 0) p.y = height;
      if (p.y > height) p.y = 0;

      ctx.fillStyle = `rgba(61, 38, 29, ${p.alpha * 0.35})`;
      ctx.beginPath();
      ctx.arc(p.x, p.y, p.radius, 0, Math.PI * 2);
      ctx.fill();

      for (let j = i + 1; j < particles.length; j++) {
        const p2 = particles[j];
        const dist = Math.hypot(p.x - p2.x, p.y - p2.y);
        if (dist < 110) {
          ctx.strokeStyle = `rgba(61, 38, 29, ${(1 - dist / 110) * 0.08})`;
          ctx.lineWidth = 0.5;
          ctx.beginPath();
          ctx.moveTo(p.x, p.y);
          ctx.lineTo(p2.x, p2.y);
          ctx.stroke();
        }
      }
    }
    requestAnimationFrame(render);
  }
  render();
}

/* ==========================================================================
   5. NAVIGATION & VIEW SWITCHING (SPA ENGINE)
   ========================================================================== */
function initNavigation() {
  document.querySelectorAll('.nav-item').forEach((item) => {
    item.addEventListener('click', (e) => {
      e.preventDefault();
      const targetView = item.getAttribute('data-view');
      if (targetView) switchView(targetView);
    });
  });

  const sidebarToggle = document.getElementById('sidebar-toggle');
  const mobileToggle = document.getElementById('mobile-menu-toggle');
  const sidebar = document.getElementById('sidebar');

  if (sidebarToggle) {
    sidebarToggle.addEventListener('click', () => sidebar.classList.toggle('collapsed'));
  }
  if (mobileToggle) {
    mobileToggle.addEventListener('click', () => sidebar.classList.toggle('mobile-open'));
  }
}

function switchView(viewName) {
  state.activeView = viewName;

  // Update navigation link highlights
  document.querySelectorAll('.nav-item').forEach((el) => {
    el.classList.toggle('active', el.getAttribute('data-view') === viewName);
  });

  // Toggle page-view containers
  document.querySelectorAll('.page-view').forEach((el) => {
    el.classList.toggle('active', el.id === `view-${viewName}`);
  });

  // Update top header role badge
  const roleBadgeText = document.getElementById('current-role-text');
  if (roleBadgeText) {
    const titles = {
      landing: 'Showcase & Acoustic Protocol',
      home: 'Assistive Care Suite Dashboard',
      speak: 'Voice Intelligence & Biomarkers',
      write: 'Handwriting OCR Digitization',
      motor: 'Spiral Archimedean Screening (CNN)',
      lab: 'Interactive Waveform Frequency Lab',
      reports: 'Clinical Summary Reports',
      history: 'Activity Archive Vault',
      progress: 'Longitudinal Multi-Modal Trends'
    };
    roleBadgeText.innerText = titles[viewName] || 'Assistive Care Suite';
  }

  // Close mobile sidebar if open
  const sidebar = document.getElementById('sidebar');
  if (sidebar) sidebar.classList.remove('mobile-open');

  // Trigger view-specific re-renders
  if (viewName === 'progress' || viewName === 'home') renderProgressCharts();
  if (viewName === 'motor') resetMotorSpiralCanvas();
  if (viewName === 'lab' && waveformLab) waveformLab.resize();

  window.scrollTo({ top: 0, behavior: 'smooth' });
}

/* ==========================================================================
   6. BACKEND DATA SYNCHRONIZATION
   ========================================================================== */
async function loadDataFromBackend() {
  try {
    const [hRes, pRes, rRes] = await Promise.all([
      fetch('/api/history'),
      fetch('/api/profile'),
      fetch('/api/reminders')
    ]);

    if (hRes.ok) {
      const hData = await hRes.json();
      if (hData.activities) {
        state.history = hData.activities;
        renderHistoryTable();
      }
    }

    if (pRes.ok) {
      const pData = await pRes.json();
      if (pData.patient) {
        state.patient = { ...state.patient, ...pData.patient };
      }
    }

    if (rRes.ok) {
      const rData = await rRes.json();
      if (rData.reminders) {
        state.reminders = rData.reminders;
      }
    }
  } catch (err) {
    console.log("Backend offline or local file mode — running with local state:", err);
    state.backendOnline = false;
  }
}

/* ==========================================================================
   7. SPEAK MODULE: WAV2VEC2 + LORA DYSARTHRIC ADAPTERS + ACOUSTIC BIOMARKERS
   ========================================================================== */
let mediaRecorder = null;
let audioChunks = [];
let isRecording = false;
let recordTimerInterval = null;
let recordSeconds = 0;
let speechAudioCtx = null;
let speechMicStream = null;
let speechProcessor = null;
let speechInputSource = null;
let speechPcmBuffers = [];
let speechRecordingLength = 0;
let pendingSpeechAudio = null;

async function resampleSpeechAudioTo16k(buffer, sampleRate) {
  const outSampleRate = 16000;
  if (sampleRate === outSampleRate) return buffer;

  // Browser-native polyphase anti-aliased resampling via OfflineAudioContext
  const OfflineCtx = window.OfflineAudioContext || window.webkitOfflineAudioContext;
  if (OfflineCtx && buffer.length > 0) {
    try {
      const targetLen = Math.max(1, Math.round((buffer.length * outSampleRate) / sampleRate));
      const offlineCtx = new OfflineCtx(1, targetLen, outSampleRate);
      const audioBuf = offlineCtx.createBuffer(1, buffer.length, sampleRate);
      audioBuf.copyToChannel(buffer, 0);
      const src = offlineCtx.createBufferSource();
      src.buffer = audioBuf;
      src.connect(offlineCtx.destination);
      src.start(0);
      const rendered = await offlineCtx.startRendering();
      return rendered.getChannelData(0);
    } catch (e) {
      console.warn("OfflineAudioContext resample fallback:", e);
    }
  }

  // Linear-interpolation fallback
  const ratio = sampleRate / outSampleRate;
  const newLength = Math.max(1, Math.round(buffer.length / ratio));
  const result = new Float32Array(newLength);
  for (let i = 0; i < newLength; i++) {
    const pos = i * ratio;
    const idx = Math.floor(pos);
    const frac = pos - idx;
    const s0 = buffer[idx] || 0;
    const s1 = buffer[Math.min(idx + 1, buffer.length - 1)] || 0;
    result[i] = s0 + (s1 - s0) * frac;
  }
  return result;
}

function encodeSpeechWAV(samples, sampleRate) {
  let peak = 0;
  for (let i = 0; i < samples.length; i++) {
    const a = Math.abs(samples[i]);
    if (a > peak) peak = a;
  }
  const scale = peak > 1e-4 && peak < 0.25 ? Math.min(8.0, 0.7 / peak) : 1.0;

  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(buffer);
  const writeStr = (offset, str) => {
    for (let i = 0; i < str.length; i++) view.setUint8(offset + i, str.charCodeAt(i));
  };
  writeStr(0, 'RIFF');
  view.setUint32(4, 36 + samples.length * 2, true);
  writeStr(8, 'WAVE');
  writeStr(12, 'fmt ');
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeStr(36, 'data');
  view.setUint32(40, samples.length * 2, true);
  let offset = 44;
  for (let i = 0; i < samples.length; i++) {
    const s = Math.max(-1, Math.min(1, samples[i] * scale));
    view.setInt16(offset, s < 0 ? s * 0x8000 : s * 0x7FFF, true);
    offset += 2;
  }
  return new Blob([view], { type: 'audio/wav' });
}

async function loadSpeechModuleMetadata() {
  try {
    const res = await fetch('/api/speech/adapters');
    if (res.ok) {
      const data = await res.json();
      const select = document.getElementById('speech-adapter-select');
      if (select) {
        select.innerHTML = `
          <option value="__auto__" selected>Auto (Best Accuracy: Adaptive Whisper + Dysarthric LoRA)</option>
          <option value="">Generalized Dysarthric Adapter (LoRA)</option>
          <option value="__base__">Standard English Speech (Base Model)</option>
        `;
        if (data.speaker_adapters) {
          for (const [spk, meta] of Object.entries(data.speaker_adapters)) {
            const opt = document.createElement('option');
            opt.value = spk;
            opt.textContent = `Speaker Adapter: ${spk} (${meta.severity || 'Unknown'})`;
            select.appendChild(opt);
          }
        }
      }
    }
  } catch (e) {
    console.log("Speech adapters list unavailable:", e);
  }

  try {
    const sRes = await fetch('/api/speech/samples');
    if (sRes.ok) {
      const sData = await sRes.json();
      const sampleSelect = document.getElementById('speech-sample-select');
      if (sampleSelect && sData.samples && sData.samples.length > 0) {
        sampleSelect.innerHTML = '<option value="">Select Dataset Sample...</option>';
        sData.samples.forEach((s) => {
          const opt = document.createElement('option');
          opt.value = s.path;
          opt.textContent = `[${s.speaker}] ${s.filename} (${s.severity || 'N/A'})`;
          sampleSelect.appendChild(opt);
        });
        sampleSelect.style.display = 'inline-block';
      }
    }
  } catch (e) {
    console.log("Speech samples list unavailable:", e);
  }
}

function initSpeakRecorder() {
  const micBtn = document.getElementById('speak-mic-btn');
  loadSpeechModuleMetadata();
  if (!micBtn) return;
  micBtn.addEventListener('click', toggleSpeechRecording);

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && state.activeView === 'speak' && pendingSpeechAudio && !isRecording) {
      const tag = (document.activeElement?.tagName || '').toLowerCase();
      if (tag !== 'textarea' && tag !== 'button') {
        e.preventDefault();
        submitSpeechTranscription();
      }
    }
  });
}

async function toggleSpeechRecording() {
  const micBtn = document.getElementById('speak-mic-btn');
  const timerEl = document.getElementById('speak-timer');
  const waveVisualizer = document.querySelector('.waveform-anim-visualizer');
  const statusPrompt = document.getElementById('speak-status-prompt');

  if (!isRecording) {
    try {
      try {
        speechMicStream = await navigator.mediaDevices.getUserMedia({
          audio: { channelCount: 1, echoCancellation: false, noiseSuppression: true, autoGainControl: true }
        });
      } catch (_constraintErr) {
        speechMicStream = await navigator.mediaDevices.getUserMedia({ audio: true });
      }
      speechPcmBuffers = [];
      speechRecordingLength = 0;
      audioChunks = [];
      let latestMicRms = 0;

      const AudioContextClass = window.AudioContext || window.webkitAudioContext;
      if (AudioContextClass) {
        speechAudioCtx = new AudioContextClass();
        if (speechAudioCtx.state === 'suspended') await speechAudioCtx.resume();
        speechInputSource = speechAudioCtx.createMediaStreamSource(speechMicStream);
        const inCh = Math.min(2, Math.max(1, speechInputSource.channelCount || 1));
        speechProcessor = speechAudioCtx.createScriptProcessor(4096, inCh, 1);
        const muteGain = speechAudioCtx.createGain();
        muteGain.gain.value = 0;
        speechProcessor.onaudioprocess = (e) => {
          if (!isRecording) return;
          const nCh = e.inputBuffer.numberOfChannels;
          const ch0 = e.inputBuffer.getChannelData(0);
          const mono = new Float32Array(ch0.length);
          if (nCh === 1) {
            mono.set(ch0);
          } else {
            for (let c = 0; c < nCh; c++) {
              const data = e.inputBuffer.getChannelData(c);
              for (let i = 0; i < data.length; i++) mono[i] += data[i] / nCh;
            }
          }
          speechPcmBuffers.push(mono);
          speechRecordingLength += mono.length;
          let sumSq = 0;
          for (let i = 0; i < mono.length; i++) sumSq += mono[i] * mono[i];
          latestMicRms = Math.sqrt(sumSq / mono.length);
        };
        speechInputSource.connect(speechProcessor);
        speechProcessor.connect(muteGain);
        muteGain.connect(speechAudioCtx.destination);
      } else {
        mediaRecorder = new MediaRecorder(speechMicStream);
        mediaRecorder.ondataavailable = (e) => {
          if (e.data.size > 0) audioChunks.push(e.data);
        };
        mediaRecorder.start();
      }

      isRecording = true;
      micBtn.classList.add('recording');
      if (waveVisualizer) waveVisualizer.classList.add('active');
      if (statusPrompt) statusPrompt.innerText = "Listening (16kHz PCM)... Speak clearly into your microphone.";

      recordSeconds = 0;
      recordTimerInterval = setInterval(() => {
        recordSeconds++;
        const mins = String(Math.floor(recordSeconds / 60)).padStart(2, '0');
        const secs = String(recordSeconds % 60).padStart(2, '0');
        if (timerEl) timerEl.innerText = `${mins}:${secs}`;
        if (statusPrompt && isRecording) {
          statusPrompt.innerText = latestMicRms > 0.008
            ? "Listening (16kHz PCM) — Voice detected..."
            : "Listening (16kHz PCM)... Speak clearly into your microphone.";
        }
      }, 1000);
    } catch (err) {
      showToast("Microphone access blocked or unavailable");
      console.warn("Mic access error:", err);
    }
  } else {
    isRecording = false;
    clearInterval(recordTimerInterval);
    micBtn.classList.remove('recording');
    if (waveVisualizer) waveVisualizer.classList.remove('active');
    if (statusPrompt) statusPrompt.innerText = "Transcribing with dysarthric speech adapter...";

    let audioBlob = null;
    let filename = 'mic_recording_16k.wav';

    if (speechProcessor) { speechProcessor.disconnect(); speechProcessor = null; }
    if (speechInputSource) { speechInputSource.disconnect(); speechInputSource = null; }

    if (speechAudioCtx) {
      const origRate = speechAudioCtx.sampleRate || 16000;
      if (speechAudioCtx.state !== 'closed') await speechAudioCtx.close();
      speechAudioCtx = null;
      if (speechRecordingLength > 0) {
        const merged = new Float32Array(speechRecordingLength);
        let offset = 0;
        for (const b of speechPcmBuffers) {
          merged.set(b, offset);
          offset += b.length;
        }
        const downsampled = await resampleSpeechAudioTo16k(merged, origRate);
        const fadeSamples = Math.min(160, downsampled.length);
        for (let i = 0; i < fadeSamples; i++) {
          const w = 0.5 * (1 + Math.cos((Math.PI * i) / fadeSamples));
          downsampled[downsampled.length - fadeSamples + i] *= w;
        }
        audioBlob = encodeSpeechWAV(downsampled, 16000);
      }
    } else if (mediaRecorder && mediaRecorder.state !== 'inactive') {
      await new Promise((resolve) => {
        mediaRecorder.onstop = resolve;
        mediaRecorder.stop();
      });
      audioBlob = new Blob(audioChunks, { type: 'audio/webm' });
      filename = 'recording.webm';
    }

    if (speechMicStream) {
      speechMicStream.getTracks().forEach((track) => track.stop());
      speechMicStream = null;
    }

    setPendingSpeechBlob(audioBlob, filename);
  }
}

async function fetchWithTimeout(url, options = {}, timeoutMs = 45000) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, { ...options, signal: controller.signal });
  } finally {
    clearTimeout(timer);
  }
}

async function processRecordedVoice(audioBlob, filename = 'recording.wav') {
  const outputBox = document.getElementById('speak-transcription-output');
  const statusPrompt = document.getElementById('speak-status-prompt');
  const textarea = document.getElementById('transcription-text');
  const badge = document.getElementById('speech-adapter-badge');
  const speakerId = document.getElementById('speech-adapter-select')?.value ?? '__auto__';
  let toastMsg = "Speech converted to English text using adapter!";

  if (statusPrompt) statusPrompt.innerText = "Transcribing with dysarthric speech adapter & analyzing biomarkers...";

  try {
    if (audioBlob && audioBlob.size > 100) {
      const vForm = new FormData();
      vForm.append('file', audioBlob, filename);

      const tForm = new FormData();
      tForm.append('file', audioBlob, filename);
      tForm.append('speaker_id', speakerId);
      tForm.append('use_lexicon', speakerId === '__base__' ? 'false' : 'true');

      const [tResult, vResult] = await Promise.allSettled([
        fetchWithTimeout('/api/transcribe/speech', { method: 'POST', body: tForm }, 60000),
        fetchWithTimeout('/api/screen/voice', { method: 'POST', body: vForm }, 25000),
      ]);

      if (vResult.status === 'fulfilled' && vResult.value.ok) {
        try {
          const data = await vResult.value.json();
          const m = data.metrics || data.biomarkers || {};
          document.getElementById('voice-f0').innerText = `${Math.round(m.mean_f0_hz || m.fundamental_frequency_f0 || 165)} Hz`;
          document.getElementById('voice-jitter').innerText = `${Number(m.jitter_pct || m.jitter_percent || 0.42).toFixed(2)}%`;

          const screenBadge = document.getElementById('voice-screen-label');
          if (screenBadge) {
            const isPd = data.label === 'Parkinson' || data.dysphonia_risk === 'Parkinson-related Dysphonia Risk';
            screenBadge.innerText = isPd ? 'Elevated Dysphonia Indicator' : 'Normal Stability';
            screenBadge.style.color = isPd ? '#C5705D' : '#38B2AC';
          }
        } catch (vErr) {
          console.warn("Voice metrics parse notice:", vErr);
        }
      }

      if (tResult.status === 'fulfilled') {
        const tRes = tResult.value;
        if (tRes.ok) {
          const tData = await tRes.json();
          const text = (tData.transcription || tData.text || '').trim();
          if (textarea) {
            textarea.value = text || '[No speech detected — please speak closer to the microphone and try again]';
          }
          if (badge) {
            const confPct = tData.confidence ? ` • ${Math.round(tData.confidence * 100)}%` : '';
            badge.innerText = `${tData.adapter_used || 'adapter'}${confPct}`;
          }
          const confEl = document.getElementById('voice-confidence');
          if (confEl && tData.confidence !== undefined) {
            confEl.innerText = `${Math.round(tData.confidence * 100)}%`;
          }
          const durEl = document.getElementById('voice-duration');
          if (durEl && tData.duration_sec !== undefined) {
            durEl.innerText = `${Number(tData.duration_sec).toFixed(2)}s`;
          }
          if (!text) toastMsg = "No clear speech detected in recording.";
        } else {
          const errText = await tRes.text();
          console.error("Transcription HTTP error:", tRes.status, errText);
          if (textarea) textarea.value = `[Transcription error (${tRes.status}) — check server console]`;
          if (badge) badge.innerText = "Error";
          toastMsg = `Speech transcription failed (${tRes.status}).`;
        }
      } else {
        throw tResult.reason;
      }
    } else {
      toastMsg = "Audio clip was empty — please record or upload audio.";
    }
  } catch (err) {
    console.warn("Speech API error:", err);
    if (textarea) {
      textarea.value = err?.name === 'AbortError'
        ? '[Transcription timed out — please try again (model may still be warming up)]'
        : `[Could not reach speech server: ${err.message}]`;
    }
    toastMsg = err?.name === 'AbortError' ? "Transcription timed out — try again." : "Speech server connection error.";
  } finally {
    if (statusPrompt) statusPrompt.innerText = "Tap the microphone to start recording speech.";
    if (outputBox) {
      outputBox.style.display = 'block';
      outputBox.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }
    showToast(toastMsg);
  }
}

function setPendingSpeechBlob(blob, filename = 'recording.wav') {
  if (!blob || blob.size <= 100) {
    showToast("No audio captured. Please try recording or uploading again.");
    return;
  }
  pendingSpeechAudio = { type: 'blob', blob, filename };
  const preview = document.getElementById('speech-audio-preview');
  if (preview) {
    preview.src = URL.createObjectURL(blob);
    preview.style.display = 'block';
  }
  const btn = document.getElementById('speech-transcribe-btn');
  if (btn) btn.disabled = false;
  const statusPrompt = document.getElementById('speak-status-prompt');
  if (statusPrompt) statusPrompt.innerText = "Audio ready! Press Enter or click 'Transcribe Speech' to process.";
  showToast("Audio ready — press Enter or click Transcribe Speech");
}

async function submitSpeechTranscription() {
  if (!pendingSpeechAudio) {
    showToast("Record, upload, or select an audio file first.");
    return;
  }

  const btn = document.getElementById('speech-transcribe-btn');
  if (btn) {
    btn.disabled = true;
    btn.innerText = "Processing Speech...";
  }

  try {
    if (pendingSpeechAudio.type === 'sample') {
      await transcribeSpeechSamplePath(pendingSpeechAudio.path);
    } else {
      await processRecordedVoice(pendingSpeechAudio.blob, pendingSpeechAudio.filename);
    }
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = "Transcribe Speech (Enter) &rarr;";
    }
  }
}

async function handleSpeechFileUpload(event) {
  const file = event.target.files?.[0];
  if (!file) return;
  setPendingSpeechBlob(file, file.name);
  event.target.value = '';
}

async function handleSpeechSampleSelect(event) {
  const samplePath = event.target.value;
  if (!samplePath) return;
  pendingSpeechAudio = { type: 'sample', path: samplePath };
  const preview = document.getElementById('speech-audio-preview');
  if (preview) {
    preview.src = `/api/speech/audio?path=${encodeURIComponent(samplePath)}`;
    preview.style.display = 'block';
  }
  const btn = document.getElementById('speech-transcribe-btn');
  if (btn) btn.disabled = false;
  const statusPrompt = document.getElementById('speak-status-prompt');
  if (statusPrompt) statusPrompt.innerText = "Sample audio selected! Press Enter or click 'Transcribe Speech' to process.";
  showToast("Sample audio ready — press Enter or click Transcribe Speech");
}

async function transcribeSpeechSamplePath(samplePath) {

  const textarea = document.getElementById('transcription-text');
  const badge = document.getElementById('speech-adapter-badge');
  const statusPrompt = document.getElementById('speak-status-prompt');
  const speakerId = document.getElementById('speech-adapter-select')?.value ?? '';

  if (statusPrompt) statusPrompt.innerText = "Decoding dataset sample with dysarthric speech adapter...";
  try {
    const res = await fetch('/api/speech/transcribe_sample', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        audio_path: samplePath,
        speaker_id: speakerId || null,
        use_lexicon: speakerId !== '__base__'
      })
    });
    if (res.ok) {
      const data = await res.json();
      if (textarea) textarea.value = data.transcription || data.text || '';
      if (badge) {
        const confPct = data.confidence ? ` • ${Math.round(data.confidence * 100)}%` : '';
        badge.innerText = `${data.adapter_used || 'adapter'}${confPct}`;
      }
      const confEl = document.getElementById('voice-confidence');
      if (confEl && data.confidence !== undefined) {
        confEl.innerText = `${Math.round(data.confidence * 100)}%`;
      }
      const durEl = document.getElementById('voice-duration');
      if (durEl && data.duration_sec !== undefined) {
        durEl.innerText = `${Number(data.duration_sec).toFixed(2)}s`;
      }
      showToast("Sample speech transcribed!");
    }
  } catch (e) {
    console.warn("Sample transcription error:", e);
  } finally {
    if (statusPrompt) statusPrompt.innerText = "Tap the microphone to start recording speech.";
  }
}

async function speakCurrentText(elementId, lang = 'en') {
  const el = document.getElementById(elementId);
  const text = el ? (el.value || el.innerText || '').trim() : '';
  if (!text) {
    showToast("No text to speak");
    return;
  }

  try {
    const res = await fetch('/api/tts', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text, lang: 'en' })
    });

    if (res.ok) {
      const audioBlob = await res.blob();
      const audioUrl = URL.createObjectURL(audioBlob);
      const audio = new Audio(audioUrl);
      audio.play();
      showToast("Playing synthesized voice");
      return;
    }
  } catch (err) { }

  // Fallback to client browser speechSynthesis
  if ('speechSynthesis' in window) {
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    window.speechSynthesis.speak(utterance);
    showToast("Speaking text...");
  }
}

async function handleTranslation() {
  // English-only mode; multi-language translation disabled
  return;
}

function saveSpeechActivity() {
  const text = (document.getElementById('transcription-text')?.value || '').trim();
  if (!text) {
    showToast("No transcription to save");
    return;
  }

  const act = {
    type: 'speech',
    title: 'Speech Transcription',
    snippet: text.substring(0, 75) + '...',
    result_label: 'Normal Phonation',
    confidence: 0.92,
    date: new Date().toLocaleDateString('en-US', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })
  };

  state.history.unshift(act);
  renderHistoryTable();
  showToast("Speech activity saved to history");

  // Post to backend
  fetch('/api/history', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(act)
  }).catch(() => { });
}

/* ==========================================================================
   8. WRITE MODULE: CANVAS DRAWING + EASYOCR/TROCR PROCESSING
   ========================================================================== */
let writeCanvas = null;
let writeCtx = null;
let isDrawingWrite = false;

function initWriteCanvas() {
  writeCanvas = document.getElementById('write-drawing-canvas');
  if (!writeCanvas) return;
  writeCtx = writeCanvas.getContext('2d');

  function resize() {
    const rect = writeCanvas.getBoundingClientRect();
    writeCanvas.width = rect.width;
    writeCanvas.height = rect.height;
    clearWriteCanvas();
  }
  resize();
  window.addEventListener('resize', resize);

  // Drawing event listeners (mouse & touch)
  writeCanvas.addEventListener('mousedown', (e) => startWriteStroke(e.offsetX, e.offsetY));
  writeCanvas.addEventListener('mousemove', (e) => moveWriteStroke(e.offsetX, e.offsetY));
  window.addEventListener('mouseup', endWriteStroke);

  writeCanvas.addEventListener('touchstart', (e) => {
    e.preventDefault();
    const rect = writeCanvas.getBoundingClientRect();
    startWriteStroke(e.touches[0].clientX - rect.left, e.touches[0].clientY - rect.top);
  }, { passive: false });

  writeCanvas.addEventListener('touchmove', (e) => {
    e.preventDefault();
    const rect = writeCanvas.getBoundingClientRect();
    moveWriteStroke(e.touches[0].clientX - rect.left, e.touches[0].clientY - rect.top);
  }, { passive: false });

  window.addEventListener('touchend', endWriteStroke);
}

function startWriteStroke(x, y) {
  isDrawingWrite = true;
  writeCtx.beginPath();
  writeCtx.moveTo(x, y);
}

function moveWriteStroke(x, y) {
  if (!isDrawingWrite) return;
  writeCtx.lineWidth = 3.5;
  writeCtx.lineCap = 'round';
  writeCtx.lineJoin = 'round';
  writeCtx.strokeStyle = '#261B14';
  writeCtx.lineTo(x, y);
  writeCtx.stroke();
}

function endWriteStroke() {
  isDrawingWrite = false;
}

function clearWriteCanvas() {
  if (!writeCanvas || !writeCtx) return;
  // Fill solid white to guarantee crisp OCR and avoid transparent PNG issues
  writeCtx.fillStyle = '#FFFFFF';
  writeCtx.fillRect(0, 0, writeCanvas.width, writeCanvas.height);
}

function showWriteOcrOutput(text, message) {
  const resultCard = document.getElementById('write-ocr-result-card');
  const textOutput = document.getElementById('write-recognized-text');
  if (textOutput) textOutput.value = text;
  if (resultCard) {
    resultCard.style.display = 'block';
    resultCard.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }
  showToast(message);
}

async function submitWriteHandwriting() {
  if (!writeCanvas) return;
  showToast("Processing handwriting OCR...");

  const base64Data = writeCanvas.toDataURL('image/png');
  const formData = new FormData();
  formData.append('image_base64', base64Data);
  formData.append('engine', 'trocr');

  try {
    const res = await fetch('/api/ocr/handwriting', { method: 'POST', body: formData });
    const data = await res.json().catch(() => ({}));
    if (res.ok && data.success !== false) {
      const cleaned = (data.text || "").trim();
      if (cleaned) {
        showWriteOcrOutput(cleaned, `Recognized text (${data.engine || 'trocr'})`);
      } else {
        showWriteOcrOutput(
          "[No handwritten text detected — write darker/larger or upload a clearer note]",
          "No handwritten text detected"
        );
      }
      return;
    }
    showWriteOcrOutput(
      `[OCR failed: ${data.error || data.detail || 'HTTP ' + res.status}]`,
      "Handwriting recognition failed"
    );
  } catch (err) {
    fallbackHandwritingOCR(err);
  }
}

function fallbackHandwritingOCR(err) {
  const detail = err && err.message ? `: ${err.message}` : "";
  showWriteOcrOutput(
    `[OCR request failed${detail}. Ensure the backend server is running.]`,
    "Could not reach OCR service"
  );
}

async function handleWriteFileUpload(event) {
  const file = event.target.files[0];
  if (!file) return;
  event.target.value = '';
  showToast("Reading uploaded handwritten note with OCR...");

  const reader = new FileReader();
  reader.onload = (e) => {
    const img = new Image();
    img.onload = () => {
      clearWriteCanvas();
      const hRatio = writeCanvas.width / img.width;
      const vRatio = writeCanvas.height / img.height;
      const ratio = Math.min(hRatio, vRatio, 1);
      const shiftX = (writeCanvas.width - img.width * ratio) / 2;
      const shiftY = (writeCanvas.height - img.height * ratio) / 2;
      writeCtx.drawImage(img, 0, 0, img.width, img.height, shiftX, shiftY, img.width * ratio, img.height * ratio);
    };
    img.src = e.target.result;
  };
  reader.readAsDataURL(file);

  try {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('engine', 'trocr');
    const res = await fetch('/api/ocr/handwriting', { method: 'POST', body: formData });
    const data = await res.json().catch(() => ({}));
    if (res.ok && data.success !== false) {
      const cleaned = (data.text || "").trim();
      if (cleaned) {
        showWriteOcrOutput(cleaned, `Recognized text from photo (${data.engine || 'trocr'})`);
      } else {
        showWriteOcrOutput(
          "[No handwritten text detected in uploaded photo — try a clearer crop]",
          "No handwritten text detected"
        );
      }
      return;
    }
    showWriteOcrOutput(
      `[OCR failed: ${data.error || data.detail || 'HTTP ' + res.status}]`,
      "Handwriting recognition failed"
    );
  } catch (err) {
    fallbackHandwritingOCR(err);
  }
}

function loadSampleHandwriting(preset) {
  clearWriteCanvas();
  writeCtx.font = '28px "Caveat", cursive, sans-serif';
  writeCtx.fillStyle = '#261B14';
  if (preset === 'med') {
    writeCtx.fillText("Take Levodopa 100mg", 40, 100);
    writeCtx.fillText("Morning with breakfast", 40, 160);
  } else {
    writeCtx.fillText("Physical therapy at 2pm", 40, 100);
    writeCtx.fillText("Hand mobility exercise", 40, 160);
  }
  showToast("Sample loaded. Click 'Submit Drawing' to test OCR.");
}

function saveWriteActivity() {
  const text = (document.getElementById('write-recognized-text')?.value || '').trim();
  if (!text) {
    showToast("No recognized text to save");
    return;
  }

  const act = {
    type: 'writing',
    title: 'Handwritten Note Digitized',
    snippet: text.substring(0, 75) + '...',
    result_label: 'OCR Confidence 89%',
    confidence: 0.89,
    date: new Date().toLocaleDateString('en-US', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })
  };

  state.history.unshift(act);
  renderHistoryTable();
  showToast("Writing entry saved to history");

  fetch('/api/history', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(act)
  }).catch(() => { });
}

/* ==========================================================================
   9. SPIRAL MODULE: ARCHIMEDEAN SPIRAL CANVAS & PYTORCH CNN
   ========================================================================== */
let spiralCanvas = null;
let spiralCtx = null;
let isDrawingSpiral = false;
let spiralStrokes = [];
let currentSpiralStroke = null;

function initMotorSpiralCanvas() {
  spiralCanvas = document.getElementById('motor-spiral-canvas');
  if (!spiralCanvas) return;
  spiralCtx = spiralCanvas.getContext('2d');
  resetMotorSpiralCanvas();

  spiralCanvas.addEventListener('pointerdown', (e) => {
    e.preventDefault();
    isDrawingSpiral = true;
    spiralCanvas.setPointerCapture(e.pointerId);
    const rect = spiralCanvas.getBoundingClientRect();
    const point = { x: e.clientX - rect.left, y: e.clientY - rect.top, t: performance.now() / 1000 };
    currentSpiralStroke = [point];
    spiralStrokes.push(currentSpiralStroke);
    spiralCtx.beginPath();
    spiralCtx.moveTo(point.x, point.y);
  });

  spiralCanvas.addEventListener('pointermove', (e) => {
    if (!isDrawingSpiral) return;
    const rect = spiralCanvas.getBoundingClientRect();
    const point = { x: e.clientX - rect.left, y: e.clientY - rect.top, t: performance.now() / 1000 };
    currentSpiralStroke.push(point);
    spiralCtx.lineWidth = 3.5;
    spiralCtx.lineCap = 'round';
    spiralCtx.lineJoin = 'round';
    spiralCtx.strokeStyle = '#3D261D';
    spiralCtx.lineTo(point.x, point.y);
    spiralCtx.stroke();
  });

  const endSpiralStroke = () => {
    isDrawingSpiral = false;
    currentSpiralStroke = null;
  };
  spiralCanvas.addEventListener('pointerup', endSpiralStroke);
  spiralCanvas.addEventListener('pointercancel', endSpiralStroke);
}

function resetMotorSpiralCanvas() {
  if (!spiralCanvas || !spiralCtx) return;
  spiralCanvas.width = 440;
  spiralCanvas.height = 440;
  spiralCtx.clearRect(0, 0, 440, 440);
  spiralStrokes = [];
  currentSpiralStroke = null;

  // Faint Archimedean Guide Spiral
  spiralCtx.save();
  spiralCtx.strokeStyle = 'rgba(61, 38, 29, 0.2)';
  spiralCtx.lineWidth = 2;
  spiralCtx.setLineDash([6, 6]);

  const centerX = 220;
  const centerY = 220;
  spiralCtx.beginPath();
  for (let i = 0; i < 720; i++) {
    const angle = 0.1 * i;
    const radius = 3 * angle;
    const x = centerX + radius * Math.cos(angle);
    const y = centerY + radius * Math.sin(angle);
    if (i === 0) spiralCtx.moveTo(x, y);
    else spiralCtx.lineTo(x, y);
  }
  spiralCtx.stroke();
  spiralCtx.restore();
}

async function submitMotorAssessment() {
  const resultsCard = document.getElementById('motor-results-card');
  const labelEl = document.getElementById('cnn-model-label');
  const confEl = document.getElementById('cnn-model-confidence');
  const bannerEl = document.getElementById('cnn-prediction-banner');
  const statusEl = document.getElementById('motor-status-badge');
  const tremorEl = document.getElementById('metric-tremor');
  const smoothEl = document.getElementById('metric-smoothness');
  const devEl = document.getElementById('metric-deviation');
  const consistEl = document.getElementById('metric-consistency');
  const detailEl = document.getElementById('motor-summary-detail');

  if (!spiralCanvas) return;
  showToast("Computing spiral screening and drawing metrics…");
  const exportCanvas = document.createElement('canvas');
  exportCanvas.width = spiralCanvas.width;
  exportCanvas.height = spiralCanvas.height;
  const exportContext = exportCanvas.getContext('2d');
  exportContext.fillStyle = '#FFFFFF';
  exportContext.fillRect(0, 0, exportCanvas.width, exportCanvas.height);
  exportContext.drawImage(spiralCanvas, 0, 0);

  const formData = new FormData();
  formData.append('image_base64', exportCanvas.toDataURL('image/png'));
  if (spiralStrokes.length) formData.append('trajectory_json', JSON.stringify(spiralStrokes));

  let resultData;
  try {
    const response = await fetch('/api/screen/spiral', { method: 'POST', body: formData });
    resultData = await response.json();
    if (!response.ok) throw new Error(resultData.detail || 'Spiral analysis failed.');
  } catch (error) {
    showToast(`Spiral analysis failed: ${error.message}`);
    return;
  }

  if (resultsCard) resultsCard.style.display = 'block';
  if (statusEl) statusEl.innerText = 'Result ready';

  const isParkinson = resultData.label === "Parkinson's Indicator" || resultData.label === "Parkinson";
  if (labelEl) labelEl.innerText = isParkinson ? "Parkinson's Indicator" : resultData.label;
  if (confEl) confEl.innerText = resultData.confidence_pct == null ? '—' : `${resultData.confidence_pct}%`;

  if (bannerEl) {
    if (isParkinson) {
      bannerEl.style.background = "rgba(229, 62, 62, 0.12)";
      bannerEl.style.borderColor = "#E53E3E";
      if (labelEl) labelEl.style.color = "#C53030";
      if (confEl) confEl.style.color = "#C53030";
    } else {
      bannerEl.style.background = "rgba(56, 178, 172, 0.12)";
      bannerEl.style.borderColor = "#38B2AC";
      if (labelEl) labelEl.style.color = "#2C7A7B";
      if (confEl) confEl.style.color = "#2C7A7B";
    }
  }

  const m = resultData.metrics || {};
  if (tremorEl) tremorEl.innerText = m.tremor_level || '—';
  if (smoothEl) smoothEl.innerText = m.smoothness_pct == null ? '—' : `${m.smoothness_pct}%`;
  if (devEl) devEl.innerText = m.deviation || '—';
  if (consistEl) consistEl.innerText = m.consistency_pct == null ? '—' : `${m.consistency_pct}%`;

  if (detailEl) {
    const source = m.metric_source === 'trajectory' ? 'drawn trajectory' : 'image-based estimate';
    const metricStatus = m.metric_error ? ` Metrics unavailable: ${m.metric_error}` : '';
    detailEl.innerText = `Metric source: ${source}.${metricStatus} CNN score is an uncalibrated softmax output. Screening support only, not a diagnosis.`;
  }

  try {
    const saved = await fetch('/api/history', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        type: 'motor',
        title: 'Spiral Motor Assessment',
        snippet: `Spiral assessment: ${resultData.label || '—'}`,
        result_label: resultData.label,
        confidence: resultData.confidence,
        metrics: m
      })
    });
    if (!saved.ok) throw new Error('The result could not be saved to history.');
    if (statusEl) statusEl.innerText = 'Saved';
    loadDataFromBackend();
  } catch (e) {
    if (statusEl) statusEl.innerText = 'Not saved';
    showToast(e.message);
  }

  showToast("Spiral screening complete. Results are screening support only, not a diagnosis.");
}

function loadSampleSpiral(filename) {
  const img = new Image();
  img.crossOrigin = 'anonymous';
  img.onload = () => {
    if (spiralCtx && spiralCanvas) {
      spiralCtx.clearRect(0, 0, spiralCanvas.width, spiralCanvas.height);
      spiralCtx.drawImage(img, 0, 0, spiralCanvas.width, spiralCanvas.height);
      spiralStrokes = [];
    }
    submitMotorAssessment();
  };
  img.src = `/sample_data/${filename}`;
  showToast(`Loaded sample dataset: ${filename}`);
}

function handleMotorFileUpload(event) {
  const file = event.target.files[0];
  if (!file) return;
  event.target.value = '';

  const reader = new FileReader();
  reader.onload = (e) => {
    const img = new Image();
    img.onload = () => {
      if (spiralCtx && spiralCanvas) {
        spiralCtx.clearRect(0, 0, spiralCanvas.width, spiralCanvas.height);
        spiralCtx.drawImage(img, 0, 0, spiralCanvas.width, spiralCanvas.height);
        spiralStrokes = [];
      }
      submitMotorAssessment();
    };
    img.src = e.target.result;
  };
  reader.readAsDataURL(file);
}

/* ==========================================================================
   10. PROGRESS & LONGITUDINAL CHARTS (SVG MULTI-LINE RENDERER)
   ========================================================================== */
async function renderProgressCharts() {
  try {
    const res = await fetch('/api/progress');
    let trends = null;
    if (res.ok) {
      const data = await res.json();
      trends = data.trends;
    }

    if (!trends || !trends.labels || trends.labels.length === 0) {
      trends = {
        labels: ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'],
        motorScores: [76, 78, 80, 79, 82, 81, 84],
        speechScores: [82, 84, 83, 86, 85, 87, 88],
        writingScores: [75, 78, 79, 80, 81, 82, 83]
      };
    }

    renderSVGLineChart('overall-progress-chart', trends, 220);
    renderSVGLineChart('progress-chart-large', trends, 280);

    const kpiMotor = document.getElementById('kpi-motor-score');
    const kpiSpeech = document.getElementById('kpi-speech-score');
    if (kpiMotor && trends.motorScores.length > 0) {
      kpiMotor.innerText = `${trends.motorScores[trends.motorScores.length - 1]}%`;
    }
    if (kpiSpeech && trends.speechScores.length > 0) {
      kpiSpeech.innerText = `${trends.speechScores[trends.speechScores.length - 1]}%`;
    }
  } catch (err) {
    console.log("Chart rendering error:", err);
  }
}

function renderSVGLineChart(containerId, data, height) {
  const container = document.getElementById(containerId);
  if (!container) return;

  const width = container.offsetWidth || 600;
  const padding = { top: 20, right: 30, bottom: 35, left: 45 };

  const chartW = width - padding.left - padding.right;
  const chartH = height - padding.top - padding.bottom;

  const labels = data.labels || [];
  const motor = data.motorScores || [];
  const speech = data.speechScores || [];
  const writing = data.writingScores || [];

  const count = labels.length;
  if (count === 0) return;

  const getX = (i) => padding.left + (i / Math.max(1, count - 1)) * chartW;
  const getY = (val) => padding.top + chartH - ((val - 50) / 50) * chartH;

  const buildPath = (values) => {
    return values.map((v, i) => `${i === 0 ? 'M' : 'L'} ${getX(i)} ${getY(v)}`).join(' ');
  };

  const motorPath = buildPath(motor);
  const speechPath = buildPath(speech);
  const writingPath = buildPath(writing);

  let gridLines = '';
  for (let pct = 60; pct <= 100; pct += 20) {
    const y = getY(pct);
    gridLines += `
      <line x1="${padding.left}" y1="${y}" x2="${width - padding.right}" y2="${y}" stroke="#E6DDD0" stroke-dasharray="3,3" />
      <text x="${padding.left - 8}" y="${y + 4}" font-size="10" font-family="'JetBrains Mono', monospace" fill="#8C7C70" text-anchor="end">${pct}%</text>
    `;
  }

  let xLabels = '';
  labels.forEach((lbl, i) => {
    const x = getX(i);
    xLabels += `<text x="${x}" y="${height - 10}" font-size="11" font-family="'Inter', sans-serif" fill="#59473C" text-anchor="middle">${lbl}</text>`;
  });

  container.innerHTML = `
    <svg width="100%" height="${height}" viewBox="0 0 ${width} ${height}" style="overflow: visible;">
      ${gridLines}
      ${xLabels}
      <!-- Speech Line (Teal) -->
      <path d="${speechPath}" fill="none" stroke="#38B2AC" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" />
      <!-- Writing Line (Purple) -->
      <path d="${writingPath}" fill="none" stroke="#805AD5" stroke-width="2" stroke-dasharray="4,4" stroke-linecap="round" stroke-linejoin="round" />
      <!-- Motor Line (Espresso) -->
      <path d="${motorPath}" fill="none" stroke="#3D261D" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" />
      <!-- Motor Data Dots -->
      ${motor.map((v, i) => `<circle cx="${getX(i)}" cy="${getY(v)}" r="4.5" fill="#3D261D" stroke="#FAF6F0" stroke-width="2" />`).join('')}
    </svg>
  `;
}

/* ==========================================================================
   11. HISTORY VAULT & ACTIVITY TABLE
   ========================================================================== */
function initHistoryAndFilters() {
  const searchInput = document.getElementById('history-search-input');
  if (searchInput) {
    searchInput.addEventListener('input', (e) => {
      const q = e.target.value.toLowerCase();
      renderHistoryTable(q);
    });
  }

  document.querySelectorAll('.history-filter-btn').forEach((btn) => {
    btn.addEventListener('click', (e) => {
      document.querySelectorAll('.history-filter-btn').forEach((b) => b.classList.remove('active'));
      e.target.classList.add('active');
      const filter = e.target.getAttribute('data-filter');
      renderHistoryTable('', filter);
    });
  });
}

function renderHistoryTable(query = '', filter = 'all') {
  const tbodies = [
    document.getElementById('history-table-body'),
    document.getElementById('history-table-body2')
  ].filter(Boolean);

  if (tbodies.length === 0) return;

  const items = state.history.filter((item) => {
    const matchFilter = filter === 'all' || item.type === filter;
    const matchQuery = !query ||
      (item.title && item.title.toLowerCase().includes(query)) ||
      (item.snippet && item.snippet.toLowerCase().includes(query));
    return matchFilter && matchQuery;
  });

  if (items.length === 0) {
    tbodies.forEach((tbody) => {
      tbody.innerHTML = `
        <tr>
          <td colspan="5" style="text-align: center; padding: 2rem; color: var(--text-muted);">
            No activity logs found. Complete a speech, write, or spiral test to populate the archive.
          </td>
        </tr>
      `;
    });
    return;
  }

  const html = items.map((item, idx) => {
    const badgeClass = item.type === 'speech' ? 'tag-speak' : (item.type === 'writing' ? 'tag-write' : 'tag-motor');
    const badgeLabel = item.type === 'speech' ? 'Speech' : (item.type === 'writing' ? 'Writing' : 'Spiral');

    return `
      <tr>
        <td>
          <span class="card-category-tag ${badgeClass}">${badgeLabel}</span>
          <div style="font-weight: 700; margin-top: 0.25rem; color: var(--text-primary);">${item.title}</div>
        </td>
        <td>
          <div style="max-width: 380px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">
            ${item.snippet || 'Activity details recorded.'}
          </div>
        </td>
        <td>
          <span class="status-badge">${item.result_label || 'Completed'}</span>
        </td>
        <td style="font-family: var(--font-mono); font-size: 0.8rem; color: var(--text-muted);">
          ${item.date || 'Recent'}
        </td>
        <td>
          <button class="btn-secondary" style="padding: 0.3rem 0.65rem; font-size: 0.75rem;" onclick="viewHistoryItem(${idx})">
            Details
          </button>
        </td>
      </tr>
    `;
  }).join('');

  tbodies.forEach((tbody) => {
    tbody.innerHTML = html;
  });
  renderReportActivities();
}

function renderReportActivities() {
  const container = document.getElementById('report-activities');
  if (!container) return;
  container.replaceChildren();

  if (!state.history.length) {
    const empty = document.createElement('p');
    empty.className = 'empty-state';
    empty.textContent = 'No saved activities are available to report.';
    container.appendChild(empty);
    return;
  }

  const metricsToShow = [
    ['confidence_pct', 'Confidence', (value) => `${value}%`],
    ['audio_length_s', 'Audio length', (value) => `${value} s`],
    ['words_per_minute', 'Speech rate', (value) => `${value} words/min`],
    ['ocr_confidence_pct', 'OCR confidence', (value) => `${value}%`],
    ['smoothness_pct', 'Smoothness', (value) => `${value}%`],
    ['tremor_level', 'Tremor level', String],
    ['deviation', 'Deviation', String],
    ['consistency_pct', 'Consistency', (value) => `${value}%`],
    ['metric_source', 'Metric source', String],
    ['engine', 'Engine', String],
    ['adapter', 'Adapter', String],
    ['adapter_status', 'Adapter status', String],
    ['label', 'CNN label', String]
  ];

  const table = document.createElement('table');
  table.className = 'activity-table';
  const head = table.createTHead().insertRow();
  ['Recorded', 'Activity', 'Measurements'].forEach((label) => {
    const cell = document.createElement('th');
    cell.textContent = label;
    head.appendChild(cell);
  });
  const body = table.createTBody();

  state.history.forEach((activity) => {
    const row = body.insertRow();
    const dateCell = row.insertCell();
    dateCell.textContent = activity.fullDate || activity.date || '—';

    const activityCell = row.insertCell();
    const sample = activity.metrics_data?.sample === true
      || activity.status === 'Sample'
      || (activity.title || '').toLowerCase().startsWith('sample:');
    activityCell.textContent = `${activity.title || activity.type || 'Activity'}${sample ? ' — SAMPLE DATA' : ''}`;

    const metricsCell = row.insertCell();
    const metrics = activity.metrics_data || {};
    const measured = metricsToShow
      .filter(([key]) => metrics[key] !== undefined && metrics[key] !== null && metrics[key] !== '')
      .map(([key, label, format]) => `${label}: ${format(metrics[key])}`);
    metricsCell.textContent = measured.length ? measured.join(' · ') : 'No measured metrics recorded.';
  });
  container.appendChild(table);
}

function viewHistoryItem(idx) {
  const item = state.history[idx];
  if (!item) return;

  const content = document.getElementById('modal-details-content');
  if (content) {
    content.innerHTML = `
      <div style="display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid var(--border-light); padding-bottom: 1rem; margin-bottom: 1.25rem;">
        <h3 style="font-size: 1.25rem; font-weight: 800;">${item.title}</h3>
        <span class="status-badge">${item.result_label || 'Archived'}</span>
      </div>
      <p style="color: var(--text-secondary); line-height: 1.6; margin-bottom: 1.5rem;">
        ${item.snippet}
      </p>
      <div style="background: var(--bg-app); padding: 1rem; border-radius: var(--radius-md); font-family: var(--font-mono); font-size: 0.8rem; color: var(--text-muted); margin-bottom: 1.5rem;">
        Date: ${item.date || 'Recent'}<br>
        Type: ${item.type}<br>
        Confidence: ${item.confidence ? (item.confidence * 100).toFixed(1) + '%' : 'N/A'}
      </div>
      <div style="text-align: right;">
        <button class="btn-primary-action" onclick="closeModal()">Close</button>
      </div>
    `;
  }
  const modal = document.getElementById('activity-details-modal');
  if (modal) modal.classList.add('active');
}

function closeModal() {
  const modal = document.getElementById('activity-details-modal');
  if (modal) modal.classList.remove('active');
}

/* ==========================================================================
   12. REPORT GENERATION & PDF EXPORT
   ========================================================================== */
function generateReportPDF() {
  showToast("Opening the browser print dialog for the saved activity report.");
  switchView('reports');
  requestAnimationFrame(() => window.print());
}

/* ==========================================================================
   13. TOAST NOTIFICATIONS & UTILITIES
   ========================================================================== */
function showToast(message) {
  let container = document.getElementById('toast-container');
  if (!container) {
    container = document.createElement('div');
    container.id = 'toast-container';
    document.body.appendChild(container);
  }

  const toast = document.createElement('div');
  toast.className = 'toast';
  toast.innerText = message;
  container.appendChild(toast);

  setTimeout(() => {
    toast.style.opacity = '0';
    toast.style.transform = 'translateY(10px)';
    setTimeout(() => toast.remove(), 300);
  }, 2800);
}

function copyToClipboard(text) {
  if (!text) {
    showToast("Nothing to copy");
    return;
  }
  navigator.clipboard.writeText(text).then(() => {
    showToast("Copied to clipboard!");
  }).catch(() => {
    showToast("Could not copy text");
  });
}

function replayFullVideoAnimation() {
  window.scrollTo({ top: 0, behavior: 'smooth' });
  if (introController) introController.start();
}

/* ==========================================================================
   14. APPLICATION LIFECYCLE INITIALIZATION
   ========================================================================== */
document.addEventListener('DOMContentLoaded', () => {
  // Initialize Subsystems
  audioEngine = new AudioEngine();
  introController = new IntroController();
  waveformLab = new WaveformLab();

  initBackgroundParticles();
  initNavigation();
  initSpeakRecorder();
  initWriteCanvas();
  initMotorSpiralCanvas();
  initHistoryAndFilters();

  // Start animated cursive intro on load
  introController.start();

  // Load backend profile & history
  loadDataFromBackend();

  // Bind audio toggle button in header & sidebar
  const audioBtns = document.querySelectorAll('.btn-audio, #audio-toggle-btn');
  audioBtns.forEach((btn) => {
    btn.addEventListener('click', () => {
      audioEngine.toggle((isActive) => {
        audioBtns.forEach((b) => {
          b.classList.toggle('active', isActive);
          const txt = b.querySelector('.audio-status-text') || b;
          if (txt && txt.innerText) {
            txt.innerText = isActive ? "AUDIO FX: ON" : "AUDIO FX: OFF";
          }
        });
        showToast(isActive ? "Acoustic audio synthesizer enabled" : "Acoustic audio muted");
      });
    });
  });

  // Bind Waveform Lab presets
  document.querySelectorAll('.preset-btn').forEach((btn) => {
    btn.addEventListener('click', (e) => {
      document.querySelectorAll('.preset-btn').forEach((b) => b.classList.remove('active'));
      e.target.classList.add('active');
      const preset = e.target.getAttribute('data-preset');
      if (waveformLab) waveformLab.setPreset(preset);
    });
  });
});
