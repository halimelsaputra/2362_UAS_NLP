import json
import shutil
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, File, Form, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.responses import FileResponse, JSONResponse, Response

from app.llm import generate_response, get_last_llm_status
from app.stt import transcribe_audio
from app.tts import get_audio_media_type, load_tts_model, synthesize_speech
from app.utils import detect_language_segments

load_dotenv()

app = FastAPI(title="Code-Switching Speech-to-Speech System")
MODE_ALIASES = {
    "preserve": "preserve",
    "normalize": "indonesian",
    "indonesian": "indonesian",
    "translate": "english",
    "english": "english",
}
VALID_MODES = {"preserve", "indonesian", "english"}
REALTIME_RESULTS_FILE = Path("log/realtime_results.json")
ALLOWED_ORIGINS = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:3001",
    "http://127.0.0.1:3001",
]

tts_model = None

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=[
        "X-STT-Text",
        "X-Language",
        "X-LLM-Response",
        "X-Mode",
        "X-Segment-Count",
        "X-LLM-Fallback",
        "X-LLM-Reason",
        "X-LLM-Model",
    ],
)


@app.on_event("startup")
async def startup_event():
    global tts_model
    print("[STARTUP] Loading TTS model...")
    tts_model = load_tts_model()


@app.get("/")
def root():
    return {"message": "CS Speech-to-Speech API is running!"}


@app.get("/demo", response_class=HTMLResponse)
def demo_page():
    html = """
<!doctype html>
<html lang="id">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>NLP Voice Console</title>
  <style>
    :root {
      --bg: #f2eee5;
      --paper: rgba(255, 250, 240, 0.92);
      --paper-strong: #fffdf8;
      --ink: #17212b;
      --muted: #657180;
      --line: rgba(74, 61, 46, 0.14);
      --line-strong: rgba(74, 61, 46, 0.22);
      --teal: #0f766e;
      --teal-soft: #dbf1ee;
      --amber: #c56d1b;
      --amber-soft: #fff0dc;
      --red: #b42318;
      --red-soft: #fde9e7;
      --shadow: 0 28px 60px rgba(23, 33, 43, 0.08);
    }
    * {
      box-sizing: border-box;
    }
    body {
      margin: 0;
      font-family: "Segoe UI", Tahoma, Geneva, Verdana, sans-serif;
      color: var(--ink);
      background:
        radial-gradient(circle at top left, rgba(15, 118, 110, 0.10), transparent 28%),
        radial-gradient(circle at right 20%, rgba(197, 109, 27, 0.12), transparent 24%),
        linear-gradient(180deg, rgba(255, 255, 255, 0.26), rgba(255, 255, 255, 0.0)),
        var(--bg);
      min-height: 100vh;
    }
    .wrap {
      width: min(1180px, calc(100vw - 28px));
      margin: 24px auto 42px;
    }
    .hero {
      position: relative;
      overflow: hidden;
      padding: 30px;
      border: 1px solid var(--line);
      border-radius: 28px;
      background:
        linear-gradient(135deg, rgba(255,255,255,0.85), rgba(255,250,240,0.94)),
        var(--paper);
      box-shadow: var(--shadow);
      margin-bottom: 18px;
    }
    .hero h1 {
      margin: 0 0 10px;
      font-size: clamp(2.4rem, 4vw, 4.1rem);
      line-height: 0.95;
      letter-spacing: -0.04em;
      max-width: 760px;
    }
    .hero p {
      margin: 0;
      color: var(--muted);
      font-size: 1rem;
      line-height: 1.65;
      max-width: 720px;
    }
    .hero-top {
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 24px;
    }
    .eyebrow {
      display: inline-flex;
      align-items: center;
      gap: 10px;
      margin-bottom: 14px;
      padding: 7px 12px;
      border-radius: 999px;
      background: rgba(15, 118, 110, 0.10);
      color: var(--teal);
      font-size: 0.83rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.08em;
    }
    .hero-meta {
      min-width: 250px;
      display: grid;
      gap: 10px;
    }
    .meta-card {
      padding: 14px 16px;
      border-radius: 18px;
      border: 1px solid var(--line);
      background: rgba(255,255,255,0.66);
      backdrop-filter: blur(10px);
    }
    .meta-label {
      font-size: 0.78rem;
      color: var(--muted);
      text-transform: uppercase;
      letter-spacing: 0.08em;
    }
    .meta-value {
      margin-top: 6px;
      font-size: 1rem;
      font-weight: 600;
    }
    .pipeline {
      margin-top: 22px;
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
    }
    .pipeline-step {
      padding: 10px 14px;
      border-radius: 999px;
      border: 1px solid var(--line);
      background: rgba(255,255,255,0.68);
      font-size: 0.92rem;
      color: var(--ink);
    }
    .grid {
      display: grid;
      grid-template-columns: minmax(0, 1.05fr) minmax(0, 0.95fr);
      gap: 18px;
      align-items: start;
    }
    .card {
      background: var(--paper);
      border: 1px solid var(--line);
      border-radius: 26px;
      padding: 22px;
      box-shadow: var(--shadow);
      backdrop-filter: blur(14px);
    }
    .section-title {
      margin: 0;
      font-size: 1.18rem;
      letter-spacing: -0.02em;
    }
    .section-head {
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 12px;
      margin-bottom: 18px;
    }
    .section-copy {
      margin-top: 6px;
      color: var(--muted);
      font-size: 0.94rem;
      line-height: 1.5;
    }
    .controls {
      display: flex;
      flex-wrap: wrap;
      gap: 12px;
      margin-bottom: 18px;
    }
    button, select, input[type=file], textarea {
      font: inherit;
    }
    button {
      border: 1px solid transparent;
      border-radius: 999px;
      padding: 13px 18px;
      cursor: pointer;
      transition: transform 0.18s ease, opacity 0.18s ease, background 0.18s ease, border-color 0.18s ease;
      font-weight: 600;
    }
    button:hover { transform: translateY(-1px); }
    button:disabled { cursor: not-allowed; opacity: 0.55; transform: none; }
    .primary {
      background: linear-gradient(135deg, #0f766e, #115e59);
      color: white;
      box-shadow: 0 12px 24px rgba(15, 118, 110, 0.18);
    }
    .secondary {
      background: var(--teal-soft);
      color: var(--teal);
      border-color: rgba(15, 118, 110, 0.18);
    }
    .warning {
      background: var(--amber-soft);
      color: var(--amber);
      border-color: rgba(197, 109, 27, 0.18);
    }
    .ghost {
      background: rgba(255,255,255,0.55);
      border-color: var(--line-strong);
      color: var(--ink);
    }
    .mode {
      display: grid;
      grid-template-columns: 1fr 220px;
      gap: 14px;
      margin-bottom: 18px;
    }
    select {
      width: 100%;
      border: 1px solid var(--line-strong);
      border-radius: 14px;
      padding: 12px 14px;
      background: var(--paper-strong);
      color: var(--ink);
    }
    .status {
      min-height: 54px;
      padding: 14px 16px;
      border-radius: 18px;
      border: 1px solid var(--line);
      background: rgba(255,255,255,0.62);
      font-size: 0.95rem;
      color: var(--muted);
      margin-bottom: 14px;
      line-height: 1.5;
    }
    .status.recording {
      color: var(--red);
      border-color: rgba(180, 35, 24, 0.18);
      background: var(--red-soft);
    }
    .status.ok {
      color: var(--teal);
      border-color: rgba(15, 118, 110, 0.18);
      background: var(--teal-soft);
    }
    .label {
      display: block;
      font-size: 0.79rem;
      font-weight: 700;
      color: var(--muted);
      margin-bottom: 8px;
      text-transform: uppercase;
      letter-spacing: 0.08em;
    }
    textarea {
      width: 100%;
      min-height: 148px;
      resize: vertical;
      border: 1px solid var(--line-strong);
      border-radius: 18px;
      padding: 14px 16px;
      background: var(--paper-strong);
      color: var(--ink);
      line-height: 1.55;
    }
    .stack {
      display: grid;
      gap: 16px;
    }
    audio {
      width: 100%;
      margin-top: 8px;
      height: 44px;
    }
    .hint {
      font-size: 0.9rem;
      color: var(--muted);
      line-height: 1.5;
      margin-top: 12px;
    }
    @media (max-width: 860px) {
      .hero-top {
        flex-direction: column;
      }
      .hero {
        padding: 24px;
      }
      .grid {
        grid-template-columns: 1fr;
      }
      .mode {
        grid-template-columns: 1fr;
      }
      .wrap {
        margin: 16px auto 28px;
      }
    }
    .dropzone {
      margin-top: 12px;
      padding: 16px;
      border: 1px dashed var(--line-strong);
      border-radius: 18px;
      background: rgba(255,255,255,0.52);
    }
    .dropzone input[type=file] {
      width: 100%;
      border-radius: 12px;
      padding: 10px;
      background: var(--paper-strong);
      border: 1px solid var(--line);
      color: var(--muted);
    }
    .preview-card, .result-card, .log-card {
      padding: 16px;
      border-radius: 20px;
      border: 1px solid var(--line);
      background: rgba(255,255,255,0.58);
    }
    .badge-row {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      margin-top: 14px;
    }
    .badge {
      padding: 8px 11px;
      border-radius: 999px;
      font-size: 0.82rem;
      font-weight: 600;
      border: 1px solid var(--line);
      background: rgba(255,255,255,0.7);
      color: var(--muted);
    }
    .audio-meta {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 10px;
      margin-top: 14px;
    }
    .mini {
      padding: 12px;
      border-radius: 16px;
      background: rgba(255,255,255,0.62);
      border: 1px solid var(--line);
    }
    .mini .label {
      margin-bottom: 4px;
      font-size: 0.73rem;
    }
    .mini strong {
      font-size: 0.95rem;
    }
    .result-card textarea {
      min-height: 132px;
    }
    .muted {
      color: var(--muted);
    }
    @media (max-width: 640px) {
      .audio-meta {
        grid-template-columns: 1fr;
      }
    }
  </style>
</head>
<body>
  <main class="wrap">
    <section class="hero">
      <div class="hero-top">
        <div>
          <div class="eyebrow">Speech-to-Speech Console</div>
          <h1>Frontend voice chat yang proper untuk pipeline NLP kamu.</h1>
          <p>Gunakan microphone browser atau upload file audio, kirim ke pipeline STT - LLM - TTS, lalu inspeksi hasil transkrip, respons, dan audio balasan dalam satu layar yang rapi.</p>
        </div>
        <div class="hero-meta">
          <div class="meta-card">
            <div class="meta-label">Build</div>
            <div class="meta-value">demo-v5</div>
          </div>
          <div class="meta-card">
            <div class="meta-label">Recommended</div>
            <div class="meta-value">Gunakan frontend ini untuk record suara</div>
          </div>
          <div class="meta-card">
            <div class="meta-label">Backend</div>
            <div class="meta-value">FastAPI endpoint /voice-chat</div>
          </div>
        </div>
      </div>
      <div class="pipeline">
        <div class="pipeline-step">1. Capture Audio</div>
        <div class="pipeline-step">2. Whisper STT</div>
        <div class="pipeline-step">3. Gemini / Fallback</div>
        <div class="pipeline-step">4. gTTS Response</div>
      </div>
    </section>
    <section class="grid">
      <div class="card">
        <div class="section-head">
          <div>
            <h2 class="section-title">Input Suara</h2>
            <div class="section-copy">Rekam langsung dari browser atau upload file audio. Setelah audio siap, kirim ke sistem untuk diproses.</div>
          </div>
        </div>
        <div class="controls">
          <button id="startBtn" type="button" class="primary" onclick="window.demoStart && window.demoStart()">Mulai Rekam</button>
          <button id="stopBtn" type="button" class="warning" disabled onclick="window.demoStop && window.demoStop()">Stop Rekam</button>
          <button id="sendBtn" type="button" class="secondary" disabled onclick="window.demoSend && window.demoSend()">Kirim ke Sistem</button>
          <button id="clearBtn" type="button" class="ghost" onclick="window.demoClear && window.demoClear()">Reset</button>
        </div>
        <div class="mode">
          <div>
            <label class="label" for="mode">Mode Output</label>
            <div class="muted">Pilih apakah jawaban mempertahankan code-switching, dinormalisasi ke Bahasa Indonesia, atau diterjemahkan ke Inggris.</div>
          </div>
          <div>
            <label class="label" for="mode">Pilihan Mode</label>
            <select id="mode">
              <option value="preserve">preserve</option>
              <option value="indonesian">indonesian</option>
              <option value="english">english</option>
            </select>
          </div>
        </div>
        <div id="status" class="status">Siap. Klik "Mulai Rekam" untuk merekam suara.</div>
        <div class="dropzone">
          <label class="label" for="fileInput">Atau Upload File Audio</label>
          <input id="fileInput" type="file" accept="audio/*" onchange="window.demoFileChange && window.demoFileChange(this)" />
          <p class="hint">Format umum seperti WAV, MP3, M4A, OGG, dan WEBM bisa dipakai selama Whisper dapat membacanya.</p>
        </div>
        <div class="stack" style="margin-top: 16px;">
          <div class="preview-card">
            <span class="label">Preview audio input</span>
            <audio id="inputAudio" controls></audio>
            <div class="audio-meta">
              <div class="mini">
                <div class="label">Status Input</div>
                <strong id="inputState">Belum ada audio</strong>
              </div>
              <div class="mini">
                <div class="label">Sumber</div>
                <strong id="inputSource">-</strong>
              </div>
              <div class="mini">
                <div class="label">Mode Aktif</div>
                <strong id="modeState">preserve</strong>
              </div>
            </div>
          </div>
        </div>
        <div class="badge-row">
          <div class="badge">Mic memakai MediaRecorder browser</div>
          <div class="badge">Bypass mic browser</div>
          <div class="badge">Terhubung ke /voice-chat</div>
        </div>
        <div class="log-card" style="margin-top: 16px;">
          <span class="label">Frontend Log</span>
          <div id="debug" class="muted">Frontend belum mengirim log.</div>
        </div>
      </div>
      <div class="card">
        <div class="section-head">
          <div>
            <h2 class="section-title">Hasil Sistem</h2>
            <div class="section-copy">Semua hasil pipeline diringkas di sini: transkrip STT, respons model, dan audio balasan akhir.</div>
          </div>
        </div>
        <div class="stack">
          <div class="result-card">
            <span class="label">Transkripsi STT</span>
            <textarea id="sttText" readonly></textarea>
          </div>
          <div class="result-card">
            <span class="label">Respons LLM</span>
            <textarea id="llmText" readonly></textarea>
          </div>
          <div class="result-card">
            <span class="label">Audio balasan</span>
            <audio id="outputAudio" controls></audio>
            <p class="hint" style="margin-bottom: 0;">Jika Gemini quota habis, sistem akan memakai fallback response supaya demo tetap berjalan.</p>
          </div>
        </div>
      </div>
    </section>
  </main>

  <script src="/demo.js?v=5"></script>
</body>
</html>
"""
    return HTMLResponse(
        content=html,
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


@app.get("/demo.js")
def demo_script():
    script = r"""
(() => {
  const startBtn = document.getElementById("startBtn");
  const stopBtn = document.getElementById("stopBtn");
  const sendBtn = document.getElementById("sendBtn");
  const clearBtn = document.getElementById("clearBtn");
  const fileInput = document.getElementById("fileInput");
  const modeSelect = document.getElementById("mode");
  const inputAudio = document.getElementById("inputAudio");
  const outputAudio = document.getElementById("outputAudio");
  const sttText = document.getElementById("sttText");
  const llmText = document.getElementById("llmText");
  const statusEl = document.getElementById("status");
  const debugEl = document.getElementById("debug");
  const inputStateEl = document.getElementById("inputState");
  const inputSourceEl = document.getElementById("inputSource");
  const modeStateEl = document.getElementById("modeState");

  let mediaRecorder = null;
  let mediaStream = null;
  let audioChunks = [];
  let currentBlob = null;
  let currentObjectUrl = null;
  let currentSource = "-";

  function debug(message) {
    console.log("[DEMO]", message);
    if (debugEl) {
      debugEl.textContent = `Log frontend: ${message}`;
    }
  }

  function setStatus(message, cls = "") {
    if (statusEl) {
      statusEl.textContent = message;
      statusEl.className = `status ${cls}`.trim();
    }
    debug(`status=${message}`);
  }

  window.onerror = function(message, source, lineno, colno) {
    debug(`window.onerror: ${message} @ ${lineno}:${colno}`);
    setStatus(`JavaScript error: ${message}`);
  };

  function clearObjectUrl() {
    if (currentObjectUrl) {
      URL.revokeObjectURL(currentObjectUrl);
      currentObjectUrl = null;
    }
  }

  function resetOutput() {
    sttText.value = "";
    llmText.value = "";
    outputAudio.removeAttribute("src");
    outputAudio.load();
  }

  function setInputMeta(state, source) {
    if (inputStateEl) {
      inputStateEl.textContent = state;
    }
    if (typeof source === "string" && inputSourceEl) {
      inputSourceEl.textContent = source;
    }
    if (modeStateEl && modeSelect) {
      modeStateEl.textContent = modeSelect.value;
    }
  }

  function setInputBlob(blob, filename, source) {
    currentBlob = new File([blob], filename, { type: blob.type || "audio/webm" });
    clearObjectUrl();
    currentObjectUrl = URL.createObjectURL(currentBlob);
    inputAudio.src = currentObjectUrl;
    inputAudio.load();
    sendBtn.disabled = false;
    currentSource = source || "-";
    setInputMeta("Audio siap", currentSource);
    setStatus("Audio siap dikirim ke sistem.", "ok");
  }

  if (!startBtn || !stopBtn || !sendBtn || !clearBtn || !fileInput) {
    setStatus("Elemen frontend tidak lengkap.");
    return;
  }

  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    setStatus("Browser ini tidak mendukung akses microphone.");
    return;
  }

  if (!window.MediaRecorder) {
    setStatus("Browser ini tidak mendukung MediaRecorder.");
    return;
  }

  if (modeStateEl && modeSelect) {
    modeStateEl.textContent = modeSelect.value;
  }

  window.demoStart = async () => {
    debug("click start");
    startBtn.textContent = "Memulai...";
    try {
      resetOutput();
      audioChunks = [];
      setInputMeta("Menyiapkan mikrofon...", "microphone");
      mediaStream = await navigator.mediaDevices.getUserMedia({ audio: true });
      mediaRecorder = new MediaRecorder(mediaStream);
      debug(`mediaRecorder mimeType=${mediaRecorder.mimeType || "unknown"}`);

      mediaRecorder.ondataavailable = (event) => {
        debug(`ondataavailable size=${event.data?.size || 0}`);
        if (event.data && event.data.size > 0) {
          audioChunks.push(event.data);
        }
      };

      mediaRecorder.onstop = () => {
        debug(`onstop chunks=${audioChunks.length}`);
        const mimeType = mediaRecorder.mimeType || "audio/webm";
        const blob = new Blob(audioChunks, { type: mimeType });
        setInputBlob(blob, `recorded.${mimeType.includes("ogg") ? "ogg" : "webm"}`, "microphone");
        mediaStream.getTracks().forEach(track => track.stop());
        mediaStream = null;
      };

      mediaRecorder.start();
      startBtn.disabled = true;
      startBtn.textContent = "Sedang Rekam";
      stopBtn.disabled = false;
      sendBtn.disabled = true;
      setInputMeta("Sedang direkam", "microphone");
      setStatus("Sedang merekam...", "recording");
    } catch (error) {
      startBtn.textContent = "Mulai Rekam";
      setInputMeta("Gagal mengakses mikrofon", "microphone");
      setStatus(`Gagal mengakses mikrofon: ${error.message}`);
    }
  };

  window.demoStop = () => {
    debug("click stop");
    if (mediaRecorder && mediaRecorder.state !== "inactive") {
      mediaRecorder.stop();
    }
    startBtn.disabled = false;
    startBtn.textContent = "Mulai Rekam";
    stopBtn.disabled = true;
    setInputMeta("Rekaman dihentikan", "microphone");
    setStatus("Rekaman selesai. Menyiapkan preview...");
  };

  window.demoFileChange = (inputEl) => {
    debug("file selected");
    const file = inputEl.files?.[0];
    if (!file) return;
    resetOutput();
    setInputBlob(file, file.name, "upload");
  };

  window.demoClear = () => {
    debug("click clear");
    currentBlob = null;
    fileInput.value = "";
    clearObjectUrl();
    startBtn.textContent = "Mulai Rekam";
    inputAudio.removeAttribute("src");
    inputAudio.load();
    resetOutput();
    sendBtn.disabled = true;
    currentSource = "-";
    setInputMeta("Belum ada audio", "-");
    setStatus("Input di-reset. Klik \"Mulai Rekam\" untuk mencoba lagi.");
  };

  window.demoSend = async () => {
    debug("click send");
    if (!currentBlob) {
      setStatus("Belum ada audio yang siap dikirim.");
      return;
    }

    sendBtn.disabled = true;
    setStatus("Mengirim audio ke backend...");

    try {
      const formData = new FormData();
      formData.append("audio", currentBlob, currentBlob.name);
      formData.append("mode", modeSelect.value);

      const response = await fetch("/voice-chat", {
        method: "POST",
        body: formData,
      });

      if (!response.ok) {
        const payload = await response.json().catch(() => ({}));
        throw new Error(payload.error || `HTTP ${response.status}`);
      }

      const audioBlob = await response.blob();
      const outputUrl = URL.createObjectURL(audioBlob);
      outputAudio.src = outputUrl;
      outputAudio.load();

      sttText.value = response.headers.get("X-STT-Text") || "";
      llmText.value = response.headers.get("X-LLM-Response") || "";
      setInputMeta("Diproses berhasil", currentSource);
      setStatus("Pipeline selesai. Audio balasan siap diputar.", "ok");
    } catch (error) {
      setStatus(`Gagal memproses audio: ${error.message}`);
    } finally {
      sendBtn.disabled = false;
    }
  };

  if (modeSelect && modeStateEl) {
    modeSelect.addEventListener("change", () => {
      modeStateEl.textContent = modeSelect.value;
      debug(`mode changed -> ${modeSelect.value}`);
    });
  }

  setInputMeta("Belum ada audio", "-");
  setStatus("Frontend aktif. Klik \"Mulai Rekam\" untuk memulai.");
  debug("demo.js loaded");
})();
"""
    return Response(
        content=script,
        media_type="application/javascript",
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


def remove_file_safely(file_path: Path):
    try:
        file_path.unlink(missing_ok=True)
    except OSError:
        pass


def sanitize_header_value(value: str | None, max_length: int = 2000) -> str:
  # HTTP header values cannot contain CR/LF or other control characters.
  raw = (value or "").replace("\r", " ").replace("\n", " ").strip()
  cleaned = "".join(ch for ch in raw if ch >= " " or ch == "\t")
  cleaned = cleaned.encode("latin-1", errors="ignore").decode("latin-1")
  if len(cleaned) > max_length:
    return cleaned[: max_length - 3].rstrip() + "..."
  return cleaned


def append_realtime_result(entry: dict):
  REALTIME_RESULTS_FILE.parent.mkdir(parents=True, exist_ok=True)

  records = []
  if REALTIME_RESULTS_FILE.exists():
    try:
      with open(REALTIME_RESULTS_FILE, "r", encoding="utf-8") as f:
        loaded = json.load(f)
        if isinstance(loaded, list):
          records = loaded
    except (json.JSONDecodeError, OSError):
      records = []

  records.append(entry)
  with open(REALTIME_RESULTS_FILE, "w", encoding="utf-8") as f:
    json.dump(records, f, ensure_ascii=False, indent=2)


@app.post("/voice-chat")
async def voice_chat(
    background_tasks: BackgroundTasks,
    audio: UploadFile = File(...),
    mode: str = Form(default="preserve"),
):
    started_at = time.time()
    started_at_iso = datetime.now(timezone.utc).isoformat()

    mode = MODE_ALIASES.get(mode, mode)
    if mode not in VALID_MODES:
        return JSONResponse(
            status_code=400,
            content={"error": f"Mode tidak valid. Pilihan: {sorted(VALID_MODES)}"},
        )

    temp_dir = Path("temp")
    temp_dir.mkdir(exist_ok=True)

    original_name = Path(audio.filename or "input.wav")
    request_id = uuid.uuid4().hex
    input_suffix = original_name.suffix or ".wav"
    temp_input = temp_dir / f"{request_id}_input{input_suffix}"

    realtime_entry = {
        "request_id": request_id,
        "started_at": started_at_iso,
        "input": {
            "filename": audio.filename or "input.wav",
            "content_type": audio.content_type,
            "mode": mode,
        },
        "status": "processing",
    }

    with open(temp_input, "wb") as f:
        shutil.copyfileobj(audio.file, f)

    realtime_entry["input"]["size_bytes"] = temp_input.stat().st_size

    try:
        print(
            "[VOICE CHAT] "
            f"filename={audio.filename!r} "
            f"content_type={audio.content_type!r} "
            f"mode={mode} "
            f"size={temp_input.stat().st_size} bytes"
        )
        stt_result = transcribe_audio(str(temp_input))
        if not stt_result:
            realtime_entry.update(
                {
                    "status": "failed",
                    "error_stage": "stt",
                    "error": "STT failed",
                    "finished_at": datetime.now(timezone.utc).isoformat(),
                    "duration_seconds": round(time.time() - started_at, 3),
                }
            )
            append_realtime_result(realtime_entry)
            return JSONResponse(status_code=400, content={"error": "STT failed"})

        text = stt_result["text"]
        language = stt_result["language"]
        segments = detect_language_segments(text)
        print(f"[VOICE CHAT] transcript={text!r}")

        response_text = generate_response(text, mode=mode)
        if not response_text:
            realtime_entry.update(
                {
                    "status": "failed",
                    "error_stage": "llm",
                    "error": "LLM failed",
                    "stt": {
                        "text": text,
                        "language": language,
                        "segment_count": len(segments),
                    },
                    "finished_at": datetime.now(timezone.utc).isoformat(),
                    "duration_seconds": round(time.time() - started_at, 3),
                }
            )
            append_realtime_result(realtime_entry)
            return JSONResponse(status_code=500, content={"error": "LLM failed"})

        llm_status = get_last_llm_status()
        print(
            "[VOICE CHAT] "
            f"llm_fallback={llm_status.get('used_fallback', False)} "
            f"llm_reason={llm_status.get('reason')!r} "
            f"llm_model={llm_status.get('model')!r}"
        )

        output_path = temp_dir / f"{request_id}_response.wav"
        tts_result = synthesize_speech(response_text, str(output_path), tts_model)
        if not tts_result:
            realtime_entry.update(
                {
                    "status": "failed",
                    "error_stage": "tts",
                    "error": "TTS failed",
                    "stt": {
                        "text": text,
                        "language": language,
                        "segment_count": len(segments),
                    },
                    "llm": {
                        "response_text": response_text,
                        "fallback_used": llm_status.get("used_fallback", False),
                        "reason": llm_status.get("reason"),
                        "model": llm_status.get("model"),
                    },
                    "finished_at": datetime.now(timezone.utc).isoformat(),
                    "duration_seconds": round(time.time() - started_at, 3),
                }
            )
            append_realtime_result(realtime_entry)
            return JSONResponse(status_code=500, content={"error": "TTS failed"})

        output_file = Path(tts_result)
        background_tasks.add_task(remove_file_safely, output_file)

        realtime_entry.update(
            {
                "status": "success",
                "stt": {
                    "text": text,
                    "language": language,
                    "segment_count": len(segments),
                },
                "llm": {
                    "response_text": response_text,
                    "fallback_used": llm_status.get("used_fallback", False),
                    "reason": llm_status.get("reason"),
                    "model": llm_status.get("model"),
                },
                "tts": {
                    "output_filename": output_file.name,
                    "media_type": get_audio_media_type(str(output_file)),
                },
                "finished_at": datetime.now(timezone.utc).isoformat(),
                "duration_seconds": round(time.time() - started_at, 3),
            }
        )
        append_realtime_result(realtime_entry)

        return FileResponse(
            path=str(output_file),
            media_type=get_audio_media_type(str(output_file)),
            filename=output_file.name,
            background=background_tasks,
            headers={
                "X-STT-Text": sanitize_header_value(text),
                "X-Language": sanitize_header_value(language),
                "X-LLM-Response": sanitize_header_value(response_text),
                "X-Mode": sanitize_header_value(mode),
                "X-Segment-Count": str(len(segments)),
                "X-LLM-Fallback": str(llm_status.get("used_fallback", False)).lower(),
                "X-LLM-Reason": sanitize_header_value(llm_status.get("reason")),
                "X-LLM-Model": sanitize_header_value(llm_status.get("model")),
            },
        )
    except Exception as exc:
        realtime_entry.update(
            {
                "status": "failed",
                "error_stage": "unexpected",
                "error": str(exc),
                "finished_at": datetime.now(timezone.utc).isoformat(),
                "duration_seconds": round(time.time() - started_at, 3),
            }
        )
        append_realtime_result(realtime_entry)
        raise
    finally:
        remove_file_safely(temp_input)
