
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

    let mediaRecorder = null;
    let mediaStream = null;
    let audioChunks = [];
    let currentBlob = null;
    let currentObjectUrl = null;

    function setStatus(message, cls = "") {
      statusEl.textContent = message;
      statusEl.className = `status ${cls}`.trim();
    }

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

    function setInputBlob(blob, filename) {
      currentBlob = new File([blob], filename, { type: blob.type || "audio/webm" });
      clearObjectUrl();
      currentObjectUrl = URL.createObjectURL(currentBlob);
      inputAudio.src = currentObjectUrl;
      inputAudio.load();
      sendBtn.disabled = false;
      setStatus("Audio siap dikirim ke sistem.", "ok");
    }

    startBtn.addEventListener("click", async () => {
      try {
        resetOutput();
        audioChunks = [];
        mediaStream = await navigator.mediaDevices.getUserMedia({ audio: true });
        mediaRecorder = new MediaRecorder(mediaStream);

        mediaRecorder.ondataavailable = (event) => {
          if (event.data && event.data.size > 0) {
            audioChunks.push(event.data);
          }
        };

        mediaRecorder.onstop = () => {
          const mimeType = mediaRecorder.mimeType || "audio/webm";
          const blob = new Blob(audioChunks, { type: mimeType });
          setInputBlob(blob, `recorded.${mimeType.includes("ogg") ? "ogg" : "webm"}`);
          mediaStream.getTracks().forEach(track => track.stop());
          mediaStream = null;
        };

        mediaRecorder.start();
        startBtn.disabled = true;
        stopBtn.disabled = false;
        sendBtn.disabled = true;
        setStatus("Sedang merekam...", "recording");
      } catch (error) {
        setStatus(`Gagal mengakses mikrofon: ${error.message}`);
      }
    });

    stopBtn.addEventListener("click", () => {
      if (mediaRecorder && mediaRecorder.state !== "inactive") {
        mediaRecorder.stop();
      }
      startBtn.disabled = false;
      stopBtn.disabled = true;
      setStatus("Rekaman selesai. Menyiapkan preview...");
    });

    fileInput.addEventListener("change", () => {
      const file = fileInput.files?.[0];
      if (!file) return;
      resetOutput();
      setInputBlob(file, file.name);
    });

    clearBtn.addEventListener("click", () => {
      currentBlob = null;
      fileInput.value = "";
      clearObjectUrl();
      inputAudio.removeAttribute("src");
      inputAudio.load();
      resetOutput();
      sendBtn.disabled = true;
      setStatus("Input di-reset. Klik \"Mulai Rekam\" untuk mencoba lagi.");
    });

    sendBtn.addEventListener("click", async () => {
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
        setStatus("Pipeline selesai. Audio balasan siap diputar.", "ok");
      } catch (error) {
        setStatus(`Gagal memproses audio: ${error.message}`);
      } finally {
        sendBtn.disabled = false;
      }
    });
  