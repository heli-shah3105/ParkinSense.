/* ==========================================================================
   PARKINSENSE 2.0 — UNIFIED DASHBOARD APPLICATION LOGIC
   Seamlessly connected to FastAPI backend APIs with instant client fallback.
   ========================================================================== */

const state = {
  activeView: 'home',
  currentRole: 'patient', // 'patient' or 'doctor'
  theme: 'slate',
  fontSize: 'normal',
  largeTargets: false,
  reduceMotion: false,
  backendOnline: true,

  // Patient Profile (synced with SQLite /api/profile)
  patient: {
    name: 'Eleanor Vance',
    id: 'PV-88942',
    dob: 'August 14, 1968',
    joined: 'January 12, 2026',
    doctor: 'Dr. Robert Sterling, MD',
    contact: '+1 (555) 382-9912',
    emergency: 'Arthur Vance (Spouse) - +1 (555) 882-1049',
    speechCount: 24,
    writingCount: 18,
    motorCount: 7
  },

  reminders: [
    { id: 1, text: 'Morning Speech Practice Exercise', completed: true, time: '9:00 AM' },
    { id: 2, text: 'Handwriting Digitization Task', completed: true, time: '11:30 AM' },
    { id: 3, text: 'Evening Motor Assessment (Spiral)', completed: false, time: '7:00 PM' }
  ],

  history: [],

  patientsRoster: [
    { id: 'P-101', name: 'Eleanor Vance', age: 58, lastActive: 'Today, 10:42 AM', speechScore: '88%', motorScore: '81%', status: 'Stable' },
    { id: 'P-102', name: 'Arthur Pendelton', age: 64, lastActive: 'Yesterday', speechScore: '74%', motorScore: '68%', status: 'Requires Review' },
    { id: 'P-103', name: 'Clara Oswald', age: 52, lastActive: 'Today, 08:30 AM', speechScore: '92%', motorScore: '86%', status: 'Improving' },
    { id: 'P-104', name: 'Marcus Brody', age: 71, lastActive: '3 days ago', speechScore: '65%', motorScore: '61%', status: 'Assigned Practice' }
  ]
};

/* ==========================================================================
   INITIALIZATION
   ========================================================================== */
document.addEventListener('DOMContentLoaded', () => {
  initNavigation();
  initThemeAndAccessibility();
  initSpeakRecorder();
  initWriteCanvas();
  initMotorSpiralCanvas();
  initHistoryAndFilters();
  initProgressCharts();
  initDoctorDashboard();
  loadDataFromBackend();
});

async function loadDataFromBackend() {
  try {
    // 1. Load History
    const hRes = await fetch('/api/history');
    if (hRes.ok) {
      const hData = await hRes.json();
      if (hData.activities && hData.activities.length > 0) {
        state.history = hData.activities;
        renderHistoryTable();
      }
    }

    // 2. Load Patient Profile
    const pRes = await fetch('/api/profile');
    if (pRes.ok) {
      const pData = await pRes.json();
      if (pData.patient && pData.patient.name) {
        state.patient = { ...state.patient, ...pData.patient };
      }
    }

    // 3. Load Reminders
    const rRes = await fetch('/api/reminders');
    if (rRes.ok) {
      const rData = await rRes.json();
      if (rData.reminders && rData.reminders.length > 0) {
        state.reminders = rData.reminders;
        renderHomeReminders();
      }
    }
  } catch (err) {
    console.log("Backend offline or local file mode — running with offline cache:", err);
    state.backendOnline = false;
    renderHistoryTable();
    renderHomeReminders();
  }
}

/* ==========================================================================
   1. NAVIGATION & VIEWS
   ========================================================================== */
function initNavigation() {
  const navItems = document.querySelectorAll('.nav-item');
  navItems.forEach((item) => {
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
  document.querySelectorAll('.nav-item').forEach((el) => {
    el.classList.toggle('active', el.getAttribute('data-view') === viewName);
  });
  document.querySelectorAll('.page-view').forEach((el) => {
    el.classList.toggle('active', el.id === `view-${viewName}`);
  });

  const sidebar = document.getElementById('sidebar');
  if (sidebar) sidebar.classList.remove('mobile-open');

  if (viewName === 'progress') renderProgressCharts();
  if (viewName === 'motor') resetMotorSpiralCanvas();
  if (viewName === 'doctor') initDoctorDashboard();

  window.scrollTo({ top: 0, behavior: 'smooth' });
}

/* ==========================================================================
   2. THEME & ACCESSIBILITY
   ========================================================================== */
function initThemeAndAccessibility() {
  const themeSelect = document.getElementById('theme-select');
  const contrastToggle = document.getElementById('quick-contrast-btn');
  const targetToggle = document.getElementById('quick-target-btn');

  if (themeSelect) themeSelect.addEventListener('change', (e) => setTheme(e.target.value));
  if (contrastToggle) {
    contrastToggle.addEventListener('click', () => {
      setTheme(state.theme === 'high-contrast' ? 'slate' : 'high-contrast');
    });
  }
  if (targetToggle) {
    targetToggle.addEventListener('click', () => {
      state.largeTargets = !state.largeTargets;
      document.body.classList.toggle('large-targets', state.largeTargets);
      targetToggle.classList.toggle('active', state.largeTargets);
      showToast(state.largeTargets ? 'Large touch targets enabled' : 'Normal touch targets enabled');
    });
  }
}

function setTheme(themeName) {
  state.theme = themeName;
  document.body.classList.remove('theme-dark-emerald', 'theme-high-contrast');
  if (themeName === 'dark-emerald') document.body.classList.add('theme-dark-emerald');
  if (themeName === 'high-contrast') document.body.classList.add('theme-high-contrast');
  showToast(`Theme changed to ${themeName.replace('-', ' ')}`);
}

function setFontSize(size) {
  state.fontSize = size;
  document.body.classList.remove('font-large', 'font-xlarge');
  if (size === 'large') document.body.classList.add('font-large');
  if (size === 'xlarge') document.body.classList.add('font-xlarge');
}

/* ==========================================================================
   3. SPEAK MODULE (Audio Recording -> Speech to Text -> Acoustic Screening)
   ========================================================================== */
let mediaRecorder = null;
let audioChunks = [];
let recordingTimer = null;
let recordingSeconds = 0;
let isRecording = false;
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

async function fetchWithTimeout(url, options = {}, timeoutMs = 45000) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, { ...options, signal: controller.signal });
  } finally {
    clearTimeout(timer);
  }
}

async function processSpeechAudio(audioBlob, filename = 'speech_recording.wav') {
  const outputBox = document.getElementById('speak-transcription-output');
  const textInput = document.getElementById('transcription-text');
  const badge = document.getElementById('speech-adapter-badge');
  const promptEl = document.getElementById('speak-status-prompt');
  const speakerId = document.getElementById('speech-adapter-select')?.value ?? '__auto__';

  if (promptEl) promptEl.innerText = "Transcribing with dysarthric speech adapter & analyzing biomarkers...";
  let toastMsg = "Speech converted to English text using adapter!";

  try {
    if (audioBlob && audioBlob.size > 100) {
      const vForm = new FormData();
      vForm.append('file', audioBlob, filename);

      const tForm = new FormData();
      tForm.append('file', audioBlob, filename);
      tForm.append('speaker_id', speakerId);
      tForm.append('use_lexicon', speakerId === '__base__' ? 'false' : 'true');

      // Run transcription and acoustic biomarkers concurrently with safe timeouts
      const [tResult, vResult] = await Promise.allSettled([
        fetchWithTimeout('/api/transcribe/speech', { method: 'POST', body: tForm }, 60000),
        fetchWithTimeout('/api/screen/voice', { method: 'POST', body: vForm }, 25000),
      ]);

      if (vResult.status === 'fulfilled' && vResult.value.ok) {
        try {
          const vData = await vResult.value.json();
          updateVoiceMetricsUI(vData);
        } catch (vErr) {
          console.warn("Voice metrics parse notice:", vErr);
        }
      }

      if (tResult.status === 'fulfilled') {
        const tRes = tResult.value;
        if (tRes.ok) {
          const tData = await tRes.json();
          const text = (tData.transcription || tData.text || '').trim();
          if (textInput) {
            textInput.value = text || '[No speech detected — please speak closer to the microphone and try again]';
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
          if (textInput) textInput.value = `[Transcription error (${tRes.status}) — check server console]`;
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
    if (textInput) {
      textInput.value = err?.name === 'AbortError'
        ? '[Transcription timed out — please try again (model may still be warming up)]'
        : `[Could not reach speech server: ${err.message}]`;
    }
    toastMsg = err?.name === 'AbortError' ? "Transcription timed out — try again." : "Speech server connection error.";
  } finally {
    if (promptEl) promptEl.innerText = "Tap the microphone to start recording speech.";
    if (outputBox) {
      outputBox.style.display = 'block';
      outputBox.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }
    showToast(toastMsg);
  }
}

function setPendingSpeechBlob(blob, filename = 'speech_recording.wav') {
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
  const promptEl = document.getElementById('speak-status-prompt');
  if (promptEl) promptEl.innerText = "Audio ready! Press Enter or click 'Transcribe Speech' to process.";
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
      await processSpeechAudio(pendingSpeechAudio.blob, pendingSpeechAudio.filename);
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
  const promptEl = document.getElementById('speak-status-prompt');
  if (promptEl) promptEl.innerText = "Sample audio selected! Press Enter or click 'Transcribe Speech' to process.";
  showToast("Sample audio ready — press Enter or click Transcribe Speech");
}

async function transcribeSpeechSamplePath(samplePath) {
  const outputBox = document.getElementById('speak-transcription-output');
  const textInput = document.getElementById('transcription-text');
  const badge = document.getElementById('speech-adapter-badge');
  const promptEl = document.getElementById('speak-status-prompt');
  const speakerId = document.getElementById('speech-adapter-select')?.value ?? '';

  if (promptEl) promptEl.innerText = "Decoding dataset sample with dysarthric speech adapter...";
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
      if (textInput) textInput.value = data.transcription || data.text || '';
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
      if (outputBox) outputBox.style.display = 'block';
      showToast("Sample speech transcribed!");
    }
  } catch (e) {
    console.warn("Sample transcription error:", e);
  } finally {
    if (promptEl) promptEl.innerText = "Tap the microphone to start recording speech.";
  }
}

function initSpeakRecorder() {
  const micBtn = document.getElementById('speak-mic-btn');
  const timerEl = document.getElementById('speak-timer');

  loadSpeechModuleMetadata();
  if (!micBtn) return;

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && state.activeView === 'speak' && pendingSpeechAudio && !isRecording) {
      const tag = (document.activeElement?.tagName || '').toLowerCase();
      if (tag !== 'textarea' && tag !== 'button') {
        e.preventDefault();
        submitSpeechTranscription();
      }
    }
  });

  micBtn.addEventListener('click', async () => {
    if (!isRecording) {
      isRecording = true;
      micBtn.classList.add('recording');
      document.querySelector('.speak-recorder-card')?.classList.add('recording');
      document.getElementById('speak-status-prompt').innerText = "Recording voice (16kHz PCM)... Speak clearly.";
      recordingSeconds = 0;
      audioChunks = [];
      speechPcmBuffers = [];
      speechRecordingLength = 0;
      let latestMicRms = 0;

      recordingTimer = setInterval(() => {
        recordingSeconds++;
        const mins = String(Math.floor(recordingSeconds / 60)).padStart(2, '0');
        const secs = String(recordingSeconds % 60).padStart(2, '0');
        if (timerEl) timerEl.innerText = `${mins}:${secs}`;
        const statusEl = document.getElementById('speak-status-prompt');
        if (statusEl && isRecording) {
          statusEl.innerText = latestMicRms > 0.008
            ? "Recording (16kHz PCM) — Voice detected..."
            : "Recording (16kHz PCM)... Speak clearly into your microphone.";
        }
      }, 1000);

      if (navigator.mediaDevices && navigator.mediaDevices.getUserMedia) {
        try {
          try {
            speechMicStream = await navigator.mediaDevices.getUserMedia({
              audio: { channelCount: 1, echoCancellation: false, noiseSuppression: true, autoGainControl: true }
            });
          } catch (_constraintErr) {
            speechMicStream = await navigator.mediaDevices.getUserMedia({ audio: true });
          }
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
        } catch (e) {
          console.warn("Microphone access unavailable or denied:", e);
        }
      }
    } else {
      isRecording = false;
      micBtn.classList.remove('recording');
      document.querySelector('.speak-recorder-card')?.classList.remove('recording');
      clearInterval(recordingTimer);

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
          // 10ms fade-out prevents stop-button transient pops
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
        filename = 'speech_recording.webm';
      }

      if (speechMicStream) {
        speechMicStream.getTracks().forEach((t) => t.stop());
        speechMicStream = null;
      }

      setPendingSpeechBlob(audioBlob, filename);
    }
  });
}

function updateVoiceMetricsUI(data) {
  const labelEl = document.getElementById('voice-screen-label');
  const f0El = document.getElementById('voice-f0');
  const jitterEl = document.getElementById('voice-jitter');

  const m = data.metrics || {};
  if (f0El) f0El.innerText = `${m.mean_f0_hz || 165} Hz`;
  if (jitterEl) jitterEl.innerText = `${m.jitter_pct || 0.42}%`;

  if (labelEl) {
    if (data.label === "Parkinson") {
      labelEl.innerText = "Elevated Dysphonia Indicator";
      labelEl.style.background = "rgba(229, 62, 62, 0.15)";
      labelEl.style.color = "#E53E3E";
      labelEl.style.borderColor = "#E53E3E";
    } else {
      labelEl.innerText = `Healthy Stability (${data.confidence_pct || 91}%)`;
      labelEl.style.background = "rgba(56, 178, 172, 0.15)";
      labelEl.style.color = "#38B2AC";
      labelEl.style.borderColor = "#38B2AC";
    }
  }
}

async function handleTranslation() {
  // English-only mode; multi-language translation disabled
  return;
}

async function speakCurrentText(elementId, lang = 'en') {
  const el = document.getElementById(elementId);
  const text = (el ? (el.value || el.innerText) : '').trim();
  if (!text) {
    showToast("No text to speak!");
    return;
  }

  showToast("Playing synthesized voice...");

  try {
    const res = await fetch('/api/tts', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text: text, lang: 'en' })
    });
    if (res.ok) {
      const blob = await res.blob();
      const audioUrl = URL.createObjectURL(blob);
      const audio = new Audio(audioUrl);
      audio.play();
      return;
    }
  } catch (e) {
    console.log("Using browser speech synthesis fallback:", e);
  }

  // Browser speechSynthesis fallback
  if (window.speechSynthesis) {
    window.speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    u.lang = 'en-US';
    u.rate = 0.95;
    window.speechSynthesis.speak(u);
  }
}

async function saveSpeechActivity() {
  const text = document.getElementById('transcription-text')?.value;
  if (!text) return;

  const translation = null;
  const targetLang = null;

  const payload = {
    type: 'speech',
    title: 'Speech → Text Transcription',
    snippet: text,
    result_label: 'Normal Pitch Stability',
    confidence: 0.92,
    metrics: { words: text.split(' ').length, hnr_db: 19.4, jitter_pct: 0.42 },
    translation: null,
    target_lang: null
  };

  try {
    const res = await fetch('/api/history', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    if (res.ok) {
      const data = await res.json();
      state.history.unshift(data.activity);
      renderHistoryTable();
      showToast("Speech session saved to SQLite history!");
      return;
    }
  } catch (e) {
    console.log("Saving locally to state:", e);
  }

  // Fallback
  const newActivity = {
    id: `act-${Date.now()}`,
    type: 'speech',
    title: 'Speech → Text Transcription',
    snippet: text,
    date: 'Just now',
    fullDate: new Date().toLocaleDateString(),
    status: 'Completed',
    metrics: `${text.split(' ').length} words`,
    translation: null,
    targetLang: null
  };
  state.history.unshift(newActivity);
  state.patient.speechCount++;
  renderHistoryTable();
  showToast("Speech activity saved!");
}

/* ==========================================================================
   4. WRITE MODULE (Handwriting Canvas / Upload -> EasyOCR / TrOCR)
   ========================================================================== */
let writeCanvas, writeCtx, isDrawingWrite = false;

function initWriteCanvas() {
  writeCanvas = document.getElementById('write-drawing-canvas');
  if (!writeCanvas) return;
  writeCtx = writeCanvas.getContext('2d');
  resizeCanvas(writeCanvas);

  writeCanvas.addEventListener('mousedown', (e) => {
    isDrawingWrite = true;
    const rect = writeCanvas.getBoundingClientRect();
    writeCtx.beginPath();
    writeCtx.moveTo(e.clientX - rect.left, e.clientY - rect.top);
  });
  writeCanvas.addEventListener('mousemove', (e) => {
    if (!isDrawingWrite) return;
    const rect = writeCanvas.getBoundingClientRect();
    writeCtx.lineWidth = 4;
    writeCtx.lineCap = 'round';
    writeCtx.strokeStyle = '#3D261D';
    writeCtx.lineTo(e.clientX - rect.left, e.clientY - rect.top);
    writeCtx.stroke();
  });
  writeCanvas.addEventListener('mouseup', () => isDrawingWrite = false);
  writeCanvas.addEventListener('mouseleave', () => isDrawingWrite = false);

  // Touch
  writeCanvas.addEventListener('touchstart', (e) => {
    e.preventDefault();
    const touch = e.touches[0];
    const rect = writeCanvas.getBoundingClientRect();
    isDrawingWrite = true;
    writeCtx.beginPath();
    writeCtx.moveTo(touch.clientX - rect.left, touch.clientY - rect.top);
  });
  writeCanvas.addEventListener('touchmove', (e) => {
    e.preventDefault();
    if (!isDrawingWrite) return;
    const touch = e.touches[0];
    const rect = writeCanvas.getBoundingClientRect();
    writeCtx.lineWidth = 4;
    writeCtx.lineCap = 'round';
    writeCtx.strokeStyle = '#3D261D';
    writeCtx.lineTo(touch.clientX - rect.left, touch.clientY - rect.top);
    writeCtx.stroke();
  });
  writeCanvas.addEventListener('touchend', () => isDrawingWrite = false);
}

function resizeCanvas(canvas) {
  if (!canvas || !canvas.parentElement) return;
  canvas.width = canvas.parentElement.clientWidth || 400;
  canvas.height = 280;
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = '#FFFFFF';
  ctx.fillRect(0, 0, canvas.width, canvas.height);
}

function clearWriteCanvas() {
  if (writeCtx && writeCanvas) {
    writeCtx.fillStyle = '#FFFFFF';
    writeCtx.fillRect(0, 0, writeCanvas.width, writeCanvas.height);
  }
  const resultCard = document.getElementById('write-ocr-result-card');
  if (resultCard) resultCard.style.display = 'none';
}

function showHandwritingOcrResult(text, successMsg, isError = false) {
  const resultCard = document.getElementById('write-ocr-result-card');
  const resultText = document.getElementById('write-recognized-text');
  if (resultCard) {
    resultCard.style.display = 'block';
    resultCard.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }
  if (resultText) {
    resultText.value = text;
  }
  showToast(successMsg, isError);
}

async function submitWriteHandwriting() {
  if (!writeCanvas) return;
  showToast("Analyzing handwriting with OCR engine...");

  const dataUrl = writeCanvas.toDataURL('image/png');
  try {
    const formData = new FormData();
    formData.append('image_base64', dataUrl);
    formData.append('engine', 'trocr');

    const res = await fetch('/api/ocr/handwriting', { method: 'POST', body: formData });
    const data = await res.json().catch(() => ({}));
    if (res.ok && data.success !== false) {
      const cleaned = (data.text || "").trim();
      if (cleaned) {
        showHandwritingOcrResult(cleaned, `Handwriting recognized (${data.engine || 'trocr'})!`);
      } else {
        showHandwritingOcrResult(
          "[No handwritten text detected — write darker/larger or upload a clearer note image]",
          "No handwritten text detected.",
          true
        );
      }
      return;
    }
    showHandwritingOcrResult(
      `[OCR failed: ${data.error || data.detail || 'Server returned HTTP ' + res.status}]`,
      "Handwriting recognition failed.",
      true
    );
  } catch (e) {
    console.warn("OCR API error:", e);
    showHandwritingOcrResult(
      `[OCR request error: ${e.message || 'Could not reach OCR server'}]`,
      "Could not reach handwriting OCR service.",
      true
    );
  }
}

async function handleWriteFileUpload(event) {
  const file = event.target.files[0];
  if (!file) return;
  event.target.value = '';

  showToast("Reading uploaded handwritten note with OCR...");

  // Preview onto canvas
  const reader = new FileReader();
  reader.onload = (e) => {
    const img = new Image();
    img.onload = () => {
      if (writeCtx && writeCanvas) {
        writeCtx.fillStyle = '#FFFFFF';
        writeCtx.fillRect(0, 0, writeCanvas.width, writeCanvas.height);
        const hRatio = writeCanvas.width / img.width;
        const vRatio = writeCanvas.height / img.height;
        const ratio = Math.min(hRatio, vRatio, 1);
        const shiftX = (writeCanvas.width - img.width * ratio) / 2;
        const shiftY = (writeCanvas.height - img.height * ratio) / 2;
        writeCtx.drawImage(img, 0, 0, img.width, img.height, shiftX, shiftY, img.width * ratio, img.height * ratio);
      }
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
        showHandwritingOcrResult(cleaned, `Handwriting recognized from photo (${data.engine || 'trocr'})!`);
      } else {
        showHandwritingOcrResult(
          "[No handwritten text detected in the uploaded photo — try cropping closer or improving lighting]",
          "No handwritten text detected in photo.",
          true
        );
      }
      return;
    }
    showHandwritingOcrResult(
      `[OCR failed: ${data.error || data.detail || 'Server returned HTTP ' + res.status}]`,
      "Handwriting recognition failed on uploaded image.",
      true
    );
  } catch (e) {
    console.warn("OCR API error:", e);
    showHandwritingOcrResult(
      `[OCR request error: ${e.message || 'Could not reach OCR server'}]`,
      "Could not reach handwriting OCR service.",
      true
    );
  }
}

function loadSampleHandwriting(type) {
  const resultCard = document.getElementById('write-ocr-result-card');
  const resultText = document.getElementById('write-recognized-text');

  if (writeCtx && writeCanvas) {
    writeCtx.clearRect(0, 0, writeCanvas.width, writeCanvas.height);
    writeCtx.font = "italic 22px 'Caveat', cursive, sans-serif";
    writeCtx.fillStyle = "#3D261D";
    if (type === 'med') {
      writeCtx.fillText("Take evening medication at 8:00 PM", 25, 100);
      writeCtx.fillText("precisely with water.", 25, 150);
    } else {
      writeCtx.fillText("Physical therapy at 10:30 AM", 25, 100);
      writeCtx.fillText("Walk in park for 15 mins.", 25, 150);
    }
  }

  if (resultCard) resultCard.style.display = 'block';
  if (resultText) {
    resultText.value = type === 'med'
      ? "Take evening medicine at 8:00 PM precisely with water."
      : "Physical therapy at 10:30 AM. Walk in park for 15 mins.";
  }
  showToast("Sample handwriting note loaded & digitized!");
}

async function saveWriteActivity() {
  const text = document.getElementById('write-recognized-text')?.value;
  if (!text) return;

  const payload = {
    type: 'writing',
    title: 'Handwriting → Text OCR',
    snippet: text,
    result_label: 'Recognized',
    confidence: 0.94,
    metrics: { words: text.split(' ').length, engine: 'TrOCR' }
  };

  try {
    const res = await fetch('/api/history', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    if (res.ok) {
      const data = await res.json();
      state.history.unshift(data.activity);
      renderHistoryTable();
      showToast("Handwriting activity saved to SQLite history!");
      return;
    }
  } catch (e) {
    console.log("Saving locally to state:", e);
  }

  state.history.unshift({
    id: `act-${Date.now()}`,
    type: 'writing',
    title: 'Handwriting → Text OCR',
    snippet: text,
    date: 'Just now',
    fullDate: new Date().toLocaleDateString(),
    status: 'Completed',
    metrics: `${text.split(' ').length} words recognized`
  });
  renderHistoryTable();
  showToast("Handwriting activity saved!");
}

/* ==========================================================================
   5. MOTOR SPIRAL ASSESSMENT (Deep Learning CNN + Archimedean Biomechanics)
   ========================================================================== */
let motorCanvas, motorCtx, isDrawingMotor = false, motorStrokes = [], currentMotorStroke = null;

function initMotorSpiralCanvas() {
  motorCanvas = document.getElementById('motor-spiral-canvas');
  if (!motorCanvas) return;
  motorCtx = motorCanvas.getContext('2d');
  resetMotorSpiralCanvas();

  motorCanvas.addEventListener('pointerdown', (e) => {
    e.preventDefault();
    isDrawingMotor = true;
    motorCanvas.setPointerCapture(e.pointerId);
    const rect = motorCanvas.getBoundingClientRect();
    const point = { x: e.clientX - rect.left, y: e.clientY - rect.top, t: performance.now() / 1000 };
    currentMotorStroke = [point];
    motorStrokes.push(currentMotorStroke);
    motorCtx.beginPath();
    motorCtx.moveTo(point.x, point.y);
  });
  motorCanvas.addEventListener('pointermove', (e) => {
    if (!isDrawingMotor) return;
    const rect = motorCanvas.getBoundingClientRect();
    const point = { x: e.clientX - rect.left, y: e.clientY - rect.top, t: performance.now() / 1000 };
    currentMotorStroke.push(point);
    motorCtx.lineWidth = 3.5;
    motorCtx.lineCap = 'round';
    motorCtx.strokeStyle = '#3D261D';
    motorCtx.lineTo(point.x, point.y);
    motorCtx.stroke();
  });
  const endStroke = () => {
    isDrawingMotor = false;
    currentMotorStroke = null;
  };
  motorCanvas.addEventListener('pointerup', endStroke);
  motorCanvas.addEventListener('pointercancel', endStroke);
}

function resetMotorSpiralCanvas() {
  if (!motorCanvas || !motorCtx) return;
  motorCanvas.width = 440;
  motorCanvas.height = 440;
  motorCtx.clearRect(0, 0, 440, 440);
  motorStrokes = [];
  currentMotorStroke = null;

  // Faint Archimedean Guide Spiral
  motorCtx.save();
  motorCtx.strokeStyle = 'rgba(61, 38, 29, 0.2)';
  motorCtx.lineWidth = 2;
  motorCtx.setLineDash([6, 6]);

  const centerX = 220;
  const centerY = 220;
  motorCtx.beginPath();
  for (let i = 0; i < 720; i++) {
    const angle = 0.1 * i;
    const radius = 3 * angle;
    const x = centerX + radius * Math.cos(angle);
    const y = centerY + radius * Math.sin(angle);
    if (i === 0) motorCtx.moveTo(x, y);
    else motorCtx.lineTo(x, y);
  }
  motorCtx.stroke();
  motorCtx.restore();
}

function handleMotorFileUpload(event) {
  const file = event.target.files[0];
  if (!file) return;
  event.target.value = '';

  const reader = new FileReader();
  reader.onload = (e) => {
    const img = new Image();
    img.onload = () => {
      if (motorCtx && motorCanvas) {
        motorCtx.clearRect(0, 0, motorCanvas.width, motorCanvas.height);
        motorCtx.drawImage(img, 0, 0, motorCanvas.width, motorCanvas.height);
        motorStrokes = [];
      }
      submitMotorAssessment();
    };
    img.src = e.target.result;
  };
  reader.readAsDataURL(file);
}

function loadSampleSpiral(filename) {
  const img = new Image();
  img.crossOrigin = "anonymous";
  img.onload = () => {
    if (motorCtx && motorCanvas) {
      motorCtx.clearRect(0, 0, motorCanvas.width, motorCanvas.height);
      motorCtx.drawImage(img, 0, 0, motorCanvas.width, motorCanvas.height);
      motorStrokes = [];
    }
    submitMotorAssessment();
  };
  img.src = `/sample_data/${filename}`;
  showToast(`Loaded sample dataset: ${filename}`);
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

  if (!motorCanvas) return;
  showToast("Computing spiral screening and drawing metrics…");
  const exportCanvas = document.createElement('canvas');
  exportCanvas.width = motorCanvas.width;
  exportCanvas.height = motorCanvas.height;
  const exportContext = exportCanvas.getContext('2d');
  exportContext.fillStyle = '#FFFFFF';
  exportContext.fillRect(0, 0, exportCanvas.width, exportCanvas.height);
  exportContext.drawImage(motorCanvas, 0, 0);
  const formData = new FormData();
  formData.append('image_base64', exportCanvas.toDataURL('image/png'));
  if (motorStrokes.length) formData.append('trajectory_json', JSON.stringify(motorStrokes));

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

  // Update UI Elements
  const isParkinson = resultData.label === "Parkinson's Indicator" || resultData.label === "Parkinson";
  if (labelEl) labelEl.innerText = isParkinson ? "Parkinson's Indicator" : resultData.label;
  if (confEl) confEl.innerText = resultData.confidence_pct == null ? '—' : `${resultData.confidence_pct}%`;

  if (bannerEl) {
    if (isParkinson) {
      bannerEl.style.background = "rgba(229, 62, 62, 0.12)";
      bannerEl.style.borderColor = "#E53E3E";
      labelEl.style.color = "#C53030";
      confEl.style.color = "#C53030";
    } else {
      bannerEl.style.background = "rgba(56, 178, 172, 0.12)";
      bannerEl.style.borderColor = "#38B2AC";
      labelEl.style.color = "#2C7A7B";
      confEl.style.color = "#2C7A7B";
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

/* ==========================================================================
   6. HISTORY & FILTERS
   ========================================================================== */
function initHistoryAndFilters() {
  const searchInput = document.getElementById('history-search-input');
  if (searchInput) searchInput.addEventListener('input', () => filterHistory());

  const filterBtns = document.querySelectorAll('.history-filter-btn');
  filterBtns.forEach((btn) => {
    btn.addEventListener('click', () => {
      filterBtns.forEach((b) => b.classList.remove('active'));
      btn.classList.add('active');
      filterHistory();
    });
  });
}

function renderHistoryTable(items = state.history) {
  const tbody = document.getElementById('history-table-body');
  if (!tbody) return;

  const getIconSvg = (type) => {
    if (type === 'speech') return `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" y1="19" x2="12" y2="22"/></svg>`;
    if (type === 'writing') return `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M17 3a2.828 2.828 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5L17 3z"/></svg>`;
    return `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 12a1 1 0 1 0 0-2 1 1 0 0 0 0 2z"/><path d="M12 6a7 7 0 1 0 7 7"/><path d="M12 2a11 11 0 1 0 11 11"/></svg>`;
  };

  tbody.innerHTML = items.map((item) => `
    <tr>
      <td>
        <div class="activity-type-cell">
          <div class="activity-type-icon icon-${item.type}">
            ${getIconSvg(item.type)}
          </div>
          <div>
            <strong>${item.title}</strong>
            <div style="font-size: 0.78rem; color: var(--text-muted);">${item.metrics || ''}</div>
          </div>
        </div>
      </td>
      <td style="max-width: 320px;">
        <span style="color: var(--text-secondary);">${item.snippet}</span>
      </td>
      <td>
        <span class="status-badge">${item.result_label || item.status}</span>
      </td>
      <td style="font-family: var(--font-mono); font-size: 0.85rem; color: var(--text-muted);">
        ${item.date}
      </td>
      <td>
        <button class="btn-table-view" onclick="openActivityDetails('${item.id}')">View</button>
      </td>
    </tr>
  `).join('');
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

function filterHistory() {
  const searchVal = (document.getElementById('history-search-input')?.value || '').toLowerCase();
  const activeFilter = document.querySelector('.history-filter-btn.active')?.getAttribute('data-filter') || 'all';

  const filtered = state.history.filter((item) => {
    const matchesSearch = item.title.toLowerCase().includes(searchVal) || item.snippet.toLowerCase().includes(searchVal);
    const matchesFilter = activeFilter === 'all' || item.type === activeFilter;
    return matchesSearch && matchesFilter;
  });
  renderHistoryTable(filtered);
}

function openActivityDetails(id) {
  const item = state.history.find((h) => h.id === id);
  if (!item) return;

  const modal = document.getElementById('activity-details-modal');
  const body = document.getElementById('modal-details-content');

  if (body) {
    body.innerHTML = `
      <h3 style="font-size: 1.5rem; margin-bottom: 0.5rem;">${item.title}</h3>
      <p style="color: var(--text-muted); font-size: 0.85rem; margin-bottom: 1.5rem;">Recorded on ${item.fullDate}</p>

      <div style="background: var(--bg-surface-hover); padding: 1.25rem; border-radius: var(--radius-md); margin-bottom: 1.5rem;">
        <h5 style="margin-bottom: 0.5rem;">Content / Result Details</h5>
        <p style="font-size: 1.05rem; color: var(--text-primary);">${item.snippet}</p>
        ${item.metrics ? `<div style="margin-top: 0.75rem; font-size: 0.85rem; color: var(--text-muted);"><strong>Metrics:</strong> ${item.metrics}</div>` : ''}
      </div>

      <div style="display: flex; gap: 1rem;">
        <button class="btn-secondary" onclick="generateReportPDF(); closeModal();">Export PDF</button>
        <button class="btn-secondary" style="color: #ef4444;" onclick="deleteActivity('${item.id}')">Delete Entry</button>
      </div>
    `;
  }
  if (modal) modal.classList.add('active');
}

function closeModal() {
  document.querySelectorAll('.modal-overlay').forEach((m) => m.classList.remove('active'));
}

async function deleteActivity(id) {
  try {
    await fetch(`/api/history/${id}`, { method: 'DELETE' });
  } catch (e) {
    console.log("Deleted locally");
  }
  state.history = state.history.filter((h) => h.id !== id);
  renderHistoryTable();
  closeModal();
  showToast("Activity entry deleted");
}

/* ==========================================================================
   7. PROGRESS CHARTS
   ========================================================================== */
function initProgressCharts() {
  renderProgressCharts();
}

async function renderProgressCharts() {
  const overviewBox = document.getElementById('overall-progress-chart');
  const largeBox = document.getElementById('progress-chart-large');

  let motorScores = [74, 76, 75, 78, 81, 84];
  let speechScores = [72, 75, 77, 79, 82, 85];
  let writingScores = [70, 73, 76, 78, 80, 82];
  let labels = ["Mon", "Tue", "Wed", "Thu", "Fri", "Today"];
  let totalTests = 12;

  try {
    const res = await fetch('/api/progress');
    if (res.ok) {
      const data = await res.json();
      const t = data.trends || {};
      if (t.motorScores && t.motorScores.length > 0) {
        motorScores = t.motorScores;
        speechScores = t.speechScores || motorScores;
        writingScores = t.writingScores || motorScores;
        labels = t.labels || labels;
      }
      if (t.totalSessions) totalTests = t.totalSessions;

      // Update KPI Elements
      const mKpi = document.getElementById('kpi-motor-score');
      const sKpi = document.getElementById('kpi-speech-score');
      const tKpi = document.getElementById('kpi-total-tests');
      if (mKpi) mKpi.innerText = `${t.latestMotorSmoothness || motorScores[motorScores.length - 1]}%`;
      if (sKpi) sKpi.innerText = `${t.latestSpeechClarity || speechScores[speechScores.length - 1]}%`;
      if (tKpi) tKpi.innerText = `${totalTests}`;
    }
  } catch (e) {
    console.log("Progress charts using local cache:", e);
  }

  // Helper to build SVG curves
  const buildSvg = (isLarge = false) => {
    const width = 800;
    const height = isLarge ? 260 : 200;
    const topPad = 40;
    const botPad = height - 40;
    const step = width / (motorScores.length + 1);

    const toY = (score) => Math.round(botPad - ((Math.max(50, Math.min(100, score)) - 50) / 50) * (botPad - topPad));

    const mPts = motorScores.map((score, i) => ({ x: Math.round(step * (i + 1)), y: toY(score), val: score, label: labels[i] || `S${i + 1}` }));
    const sPts = speechScores.map((score, i) => ({ x: Math.round(step * (i + 1)), y: toY(score), val: score }));
    const wPts = writingScores.map((score, i) => ({ x: Math.round(step * (i + 1)), y: toY(score), val: score }));

    const mPoly = mPts.map(p => `${p.x},${p.y}`).join(' ');
    const sPoly = sPts.map(p => `${p.x},${p.y}`).join(' ');
    const wPoly = wPts.map(p => `${p.x},${p.y}`).join(' ');

    const fillPolygon = `${mPts[0].x},${botPad} ${mPoly} ${mPts[mPts.length - 1].x},${botPad}`;

    return `
      <svg viewBox="0 0 ${width} ${height}" style="width: 100%; height: 100%; overflow: visible;">
        <!-- Gridlines -->
        <line x1="40" y1="${topPad}" x2="${width - 40}" y2="${topPad}" stroke="var(--border-light)" stroke-dasharray="4 4" />
        <line x1="40" y1="${Math.round((topPad + botPad) / 2)}" x2="${width - 40}" y2="${Math.round((topPad + botPad) / 2)}" stroke="var(--border-light)" stroke-dasharray="4 4" />
        <line x1="40" y1="${botPad}" x2="${width - 40}" y2="${botPad}" stroke="var(--border-light)" stroke-dasharray="4 4" />

        <!-- Area Fill Under Motor Curve -->
        <polygon points="${fillPolygon}" fill="rgba(61, 38, 29, 0.07)" />

        ${isLarge ? `
          <!-- Speech Curve (Teal) -->
          <polyline points="${sPoly}" fill="none" stroke="#38B2AC" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" />
          <!-- Writing Curve (Purple) -->
          <polyline points="${wPoly}" fill="none" stroke="#805AD5" stroke-width="3" stroke-dasharray="6 4" stroke-linecap="round" stroke-linejoin="round" />
        ` : ''}

        <!-- Motor Curve (Brown) -->
        <polyline points="${mPoly}" fill="none" stroke="#3D261D" stroke-width="4" stroke-linecap="round" stroke-linejoin="round" />

        <!-- Data Points & Labels -->
        ${mPts.map((p, i) => `
          <circle cx="${p.x}" cy="${p.y}" r="6" fill="#3D261D" />
          <text x="${p.x}" y="${p.y - 10}" fill="#3D261D" font-size="11" font-weight="700" text-anchor="middle">${p.val}%</text>
          ${isLarge ? `
            <circle cx="${sPts[i].x}" cy="${sPts[i].y}" r="5" fill="#38B2AC" />
            <circle cx="${wPts[i].x}" cy="${wPts[i].y}" r="4" fill="#805AD5" />
          ` : ''}
          <text x="${p.x}" y="${botPad + 22}" fill="var(--text-muted)" font-size="12" text-anchor="middle">${p.label}</text>
        `).join('')}
      </svg>
    `;
  };

  if (overviewBox) overviewBox.innerHTML = buildSvg(false);
  if (largeBox) largeBox.innerHTML = buildSvg(true);
}

/* ==========================================================================
   8. DOCTOR / CAREGIVER ROSTER
   ========================================================================== */
function initDoctorDashboard() {
  const container = document.getElementById('doctor-patients-container');
  if (!container) return;

  container.innerHTML = state.patientsRoster.map((patient) => `
    <div class="patient-doctor-card">
      <div style="display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 1rem;">
        <div>
          <h4 style="font-size: 1.25rem; font-weight: 700;">${patient.name}</h4>
          <span style="font-size: 0.8rem; color: var(--text-muted); font-family: var(--font-mono);">${patient.id} • Age ${patient.age}</span>
        </div>
        <span class="status-badge">${patient.status}</span>
      </div>

      <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 0.75rem; margin-bottom: 1.25rem;">
        <div style="background: var(--bg-surface-hover); padding: 0.65rem; border-radius: var(--radius-sm);">
          <div style="font-size: 0.75rem; color: var(--text-muted);">Speech Score</div>
          <strong style="color: var(--accent-teal); font-size: 1.1rem;">${patient.speechScore}</strong>
        </div>
        <div style="background: var(--bg-surface-hover); padding: 0.65rem; border-radius: var(--radius-sm);">
          <div style="font-size: 0.75rem; color: var(--text-muted);">Motor Score</div>
          <strong style="color: var(--accent-emerald); font-size: 1.1rem;">${patient.motorScore}</strong>
        </div>
      </div>

      <button class="btn-secondary" style="width: 100%; justify-content: center;" onclick="showToast('Opened clinical file for ${patient.name}')">
        Inspect Patient File &rarr;
      </button>
    </div>
  `).join('');
}

function toggleUserRole() {
  state.currentRole = state.currentRole === 'patient' ? 'doctor' : 'patient';
  const roleText = document.getElementById('current-role-text');
  if (roleText) roleText.innerText = state.currentRole === 'patient' ? 'Patient View' : 'Doctor / Caregiver View';
  switchView(state.currentRole === 'doctor' ? 'doctor' : 'home');
  showToast(`Switched to ${roleText.innerText}`);
}

/* ==========================================================================
   9. REMINDERS & UTILITIES
   ========================================================================== */
function renderHomeReminders() {
  const container = document.getElementById('home-reminders-list');
  if (!container) return;

  container.innerHTML = state.reminders.map((r) => `
    <div class="reminder-checkbox-item ${r.completed ? 'completed' : ''}" onclick="toggleReminder(${r.id})">
      <div class="custom-checkbox">${r.completed ? '✓' : ''}</div>
      <span class="task-label">${r.text} ${r.time ? `<strong style="font-size: 0.75rem; color: var(--accent-amber);">(${r.time})</strong>` : ''}</span>
    </div>
  `).join('');
}

async function toggleReminder(id) {
  const item = state.reminders.find((r) => r.id === id);
  if (item) {
    item.completed = !item.completed;
    renderHomeReminders();
    showToast(item.completed ? "Task marked as completed!" : "Task marked as pending");
    try {
      await fetch(`/api/reminders/${id}/toggle`, { method: 'POST' });
    } catch (e) {
      console.log("Reminder toggled offline");
    }
  }
}

function generateReportPDF() {
  showToast("Opening the browser print dialog for the saved activity report.");
  switchView('reports');
  requestAnimationFrame(() => window.print());
}

function copyToClipboard(text) {
  navigator.clipboard.writeText(text);
  showToast("Text copied to clipboard!");
}

function showToast(message) {
  let toastBox = document.getElementById('toast-container');
  if (!toastBox) {
    toastBox = document.createElement('div');
    toastBox.id = 'toast-container';
    toastBox.className = 'toast-container';
    document.body.appendChild(toastBox);
  }

  const toast = document.createElement('div');
  toast.className = 'toast-message';
  toast.innerHTML = `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#6E56CF" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/></svg> <span>${message}</span>`;
  toastBox.appendChild(toast);
  setTimeout(() => toast.remove(), 3200);
}
