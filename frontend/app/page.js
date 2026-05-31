"use client";

import { useEffect, useRef, useState } from "react";

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000";

const EMPTY_OUTPUT = {
  sttText: "",
  llmText: "",
  audioUrl: "",
  language: "",
  segmentCount: "",
  llmFallback: "",
  llmReason: "",
  llmModel: "",
};

const MODE_OPTIONS = [
  {
    value: "preserve",
    label: "Preserve",
    description: "Pertahankan pola campuran bahasa dari input.",
  },
  {
    value: "indonesian",
    label: "Indonesian",
    description: "Ubah jawaban menjadi Bahasa Indonesia yang rapi.",
  },
  {
    value: "english",
    label: "English",
    description: "Ubah jawaban menjadi Bahasa Inggris.",
  },
];

function formatBytes(bytes) {
  if (!bytes) return "-";
  const units = ["B", "KB", "MB"];
  let value = bytes;
  let index = 0;

  while (value >= 1024 && index < units.length - 1) {
    value /= 1024;
    index += 1;
  }

  return `${value.toFixed(index === 0 ? 0 : 1)} ${units[index]}`;
}

function cx(...values) {
  return values.filter(Boolean).join(" ");
}

function ResultText({ value, placeholder }) {
  return <div className={cx("result-text", !value && "is-empty")}>{value || placeholder}</div>;
}

export default function HomePage() {
  const [mode, setMode] = useState("preserve");
  const [isRecording, setIsRecording] = useState(false);
  const [isSending, setIsSending] = useState(false);
  const [hasInput, setHasInput] = useState(false);
  const [inputSource, setInputSource] = useState("-");
  const [inputState, setInputState] = useState("Belum ada audio");
  const [inputMeta, setInputMeta] = useState({ name: "-", size: "-" });
  const [inputPreviewUrl, setInputPreviewUrl] = useState("");
  const [output, setOutput] = useState(EMPTY_OUTPUT);

  const mediaRecorderRef = useRef(null);
  const mediaStreamRef = useRef(null);
  const audioChunksRef = useRef([]);
  const currentFileRef = useRef(null);
  const outputUrlRef = useRef("");
  const fileInputRef = useRef(null);

  useEffect(() => {
    return () => {
      if (inputPreviewUrl) {
        URL.revokeObjectURL(inputPreviewUrl);
      }

      if (outputUrlRef.current) {
        URL.revokeObjectURL(outputUrlRef.current);
      }

      if (mediaStreamRef.current) {
        mediaStreamRef.current.getTracks().forEach((track) => track.stop());
      }
    };
  }, [inputPreviewUrl]);

  function clearOutput() {
    if (outputUrlRef.current) {
      URL.revokeObjectURL(outputUrlRef.current);
      outputUrlRef.current = "";
    }
    setOutput(EMPTY_OUTPUT);
  }

  function setInputFile(file, source) {
    currentFileRef.current = file;
    setHasInput(true);
    setInputSource(source);
    setInputState(source === "microphone" ? "Rekaman siap dikirim" : "File siap dikirim");
    setInputMeta({
      name: file?.name || "-",
      size: formatBytes(file?.size || 0),
    });

    if (inputPreviewUrl) {
      URL.revokeObjectURL(inputPreviewUrl);
    }

    const previewUrl = URL.createObjectURL(file);
    setInputPreviewUrl(previewUrl);
  }

  async function handleStartRecording() {
    clearOutput();

    if (!navigator.mediaDevices?.getUserMedia) {
      setInputState("Browser tidak mendukung microphone");
      return;
    }

    if (!window.MediaRecorder) {
      setInputState("Browser tidak mendukung perekaman");
      return;
    }

    try {
      audioChunksRef.current = [];
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      mediaStreamRef.current = stream;

      const mediaRecorder = new MediaRecorder(stream);
      mediaRecorderRef.current = mediaRecorder;

      mediaRecorder.ondataavailable = (event) => {
        if (event.data && event.data.size > 0) {
          audioChunksRef.current.push(event.data);
        }
      };

      mediaRecorder.onstop = () => {
        const mimeType = mediaRecorder.mimeType || "audio/webm";
        const extension = mimeType.includes("ogg") ? "ogg" : "webm";
        const blob = new Blob(audioChunksRef.current, { type: mimeType });
        const file = new File([blob], `recorded.${extension}`, { type: mimeType });
        setInputFile(file, "Microphone");
        mediaStreamRef.current?.getTracks().forEach((track) => track.stop());
        mediaStreamRef.current = null;
        setIsRecording(false);
      };

      mediaRecorder.start();
      setIsRecording(true);
      setInputSource("Microphone");
      setInputState("Sedang merekam");
    } catch (error) {
      setInputState(`Gagal mengakses microphone: ${error.message}`);
    }
  }

  function handleStopRecording() {
    const recorder = mediaRecorderRef.current;
    if (recorder && recorder.state !== "inactive") {
      recorder.stop();
      setInputState("Menyiapkan audio hasil rekaman");
    }
  }

  function handleOpenFilePicker() {
    fileInputRef.current?.click();
  }

  function handleFileChange(event) {
    clearOutput();
    const file = event.target.files?.[0];
    if (!file) {
      return;
    }
    setInputFile(file, "Upload");
  }

  function handleReset() {
    currentFileRef.current = null;
    setHasInput(false);
    mediaRecorderRef.current = null;

    if (mediaStreamRef.current) {
      mediaStreamRef.current.getTracks().forEach((track) => track.stop());
      mediaStreamRef.current = null;
    }

    if (inputPreviewUrl) {
      URL.revokeObjectURL(inputPreviewUrl);
      setInputPreviewUrl("");
    }

    clearOutput();
    setIsRecording(false);
    setIsSending(false);
    setInputSource("-");
    setInputState("Belum ada audio");
    setInputMeta({ name: "-", size: "-" });

    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  }

  async function handleSend() {
    const file = currentFileRef.current;
    if (!file) {
      setInputState("Belum ada audio yang siap dikirim");
      return;
    }

    setIsSending(true);
    clearOutput();
    setInputState("Sedang diproses");

    try {
      const formData = new FormData();
      formData.append("audio", file, file.name);
      formData.append("mode", mode);

      const response = await fetch(`${API_BASE_URL}/voice-chat`, {
        method: "POST",
        body: formData,
      });

      if (!response.ok) {
        const payload = await response.json().catch(() => ({}));
        throw new Error(payload.error || `HTTP ${response.status}`);
      }

      const audioBlob = await response.blob();
      const audioUrl = URL.createObjectURL(audioBlob);
      outputUrlRef.current = audioUrl;

      const llmFallback = response.headers.get("X-LLM-Fallback") || "";
      const llmReason = response.headers.get("X-LLM-Reason") || "";
      const llmModel = response.headers.get("X-LLM-Model") || "";

      setOutput({
        sttText: response.headers.get("X-STT-Text") || "",
        llmText: response.headers.get("X-LLM-Response") || "",
        audioUrl,
        language: response.headers.get("X-Language") || "-",
        segmentCount: response.headers.get("X-Segment-Count") || "-",
        llmFallback,
        llmReason,
        llmModel,
      });
      setInputState("Audio sudah diproses");
    } catch (error) {
      setInputState(`Gagal memproses audio: ${error.message}`);
    } finally {
      setIsSending(false);
    }
  }

  const recordButtonLabel = isRecording ? "Stop Rekam" : "Mulai Rekam";
  const canSend = hasInput && !isSending && !isRecording;
  const hasOutput = Boolean(output.sttText || output.llmText || output.audioUrl);
  const showFallbackNote = output.llmFallback === "true";

  return (
    <main className="voice-shell">
      <section className="voice-hero">
        <div className="voice-hero-copy">
          <span className="voice-kicker">Code-Switching Voice Assistant</span>
          <h1>Code-Switching Speech-to-Speech System</h1>
        </div>
      </section>

      <section className="voice-grid">
        <div className="voice-panel voice-panel-input">
          <div className="voice-panel-head">
            <div>
              <h2>Input Audio</h2>
            </div>
          </div>

          <div className="mode-picker">
            {MODE_OPTIONS.map((option) => (
              <button
                key={option.value}
                type="button"
                className={cx("mode-card", mode === option.value && "is-active")}
                onClick={() => setMode(option.value)}
              >
                <span>{option.label}</span>
                <small>{option.description}</small>
              </button>
            ))}
          </div>

          <div className={cx("capture-card", isRecording && "is-recording")}>
            <div className="capture-orb" />
            <div className="capture-copy">
              <strong>{isRecording ? "Sedang merekam sekarang" : "Siap menerima audio"}</strong>
              <p>
                {isRecording
                  ? "Klik tombol rekam sekali lagi untuk menghentikan proses."
                  : "Gunakan microphone browser atau pilih file audio dari perangkatmu."}
              </p>
            </div>

            <div className="capture-actions">
              <button
                type="button"
                className={cx("voice-btn", "voice-btn-primary", isRecording && "is-danger")}
                onClick={isRecording ? handleStopRecording : handleStartRecording}
                disabled={isSending}
              >
                {recordButtonLabel}
              </button>

              <button
                type="button"
                className="voice-btn voice-btn-secondary"
                onClick={handleOpenFilePicker}
                disabled={isSending}
              >
                Pilih File
              </button>

              <button
                type="button"
                className="voice-btn voice-btn-solid"
                onClick={handleSend}
                disabled={!canSend}
              >
                {isSending ? "Memproses..." : "Kirim ke Sistem"}
              </button>

              <button
                type="button"
                className="voice-btn voice-btn-ghost"
                onClick={handleReset}
                disabled={isSending}
              >
                Reset
              </button>
            </div>

            <input
              ref={fileInputRef}
              className="hidden-input"
              type="file"
              accept="audio/*"
              onChange={handleFileChange}
            />
          </div>

          <div className="preview-card">
            <div className="preview-head">
              <div>
                <span className="voice-card-label">Audio Siap Diproses</span>
                <strong>{inputState}</strong>
              </div>
              <span className="preview-size">{inputMeta.size}</span>
            </div>

            <div className="preview-file">{inputMeta.name}</div>

            {hasInput ? (
              <>
                <audio controls src={inputPreviewUrl || undefined} />
                <div className="preview-badges preview-badges-bottom">
                  <span>Mode: {mode}</span>
                  <span>Input: {inputSource}</span>
                </div>
              </>
            ) : (
              <div className="empty-slot">Preview audio akan muncul di sini setelah kamu merekam atau memilih file.</div>
            )}
          </div>
        </div>

        <div className="voice-panel voice-panel-output">
          <div className="voice-panel-head">
            <div>
              <h2>Hasil Pipeline</h2>
            </div>
          </div>

          {showFallbackNote ? (
            <div className="result-alert">
              Respons AI memakai fallback lokal.
              {output.llmReason ? ` ${output.llmReason}.` : ""}
            </div>
          ) : null}

          <div className="result-stack">
            <section className="result-card">
              <span className="voice-card-label">Transkripsi STT</span>
              <ResultText
                value={output.sttText}
                placeholder="Belum ada transkrip."
              />
            </section>

            <section className="result-card">
              <span className="voice-card-label">Respons Sistem</span>
              <ResultText
                value={output.llmText}
                placeholder="Respons model akan tampil di sini."
              />
            </section>

            <section className="result-card">
              <span className="voice-card-label">Audio Balasan</span>
              {output.audioUrl ? (
                <audio controls src={output.audioUrl} />
              ) : (
                <div className="empty-slot">Audio balasan akan tampil disini.</div>
              )}
            </section>
          </div>

          <div className="result-meta">
            <div className="meta-pill">
              <span>Bahasa utama</span>
              <strong>{output.language || "-"}</strong>
            </div>
            <div className="meta-pill">
              <span>Jumlah segmen</span>
              <strong>{output.segmentCount || "-"}</strong>
            </div>
            {showFallbackNote ? (
              <div className="meta-pill">
                <span>Model</span>
                <strong>{output.llmModel || "-"}</strong>
              </div>
            ) : null}
          </div>

          {!hasOutput ? (
            <div className="result-footnote">
              Halaman ini hanya menampilkan informasi yang langsung berguna untuk penggunaan sistem.
            </div>
          ) : null}
        </div>
      </section>
    </main>
  );
}
