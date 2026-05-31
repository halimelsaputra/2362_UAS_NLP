import json
import os
from pathlib import Path

import whisper

from app.utils import normalize_codeswitch_transcript

PROGRESS_FILE = "log/progress.json"
WHISPER_MODEL_NAME = os.getenv("WHISPER_MODEL", "medium")
SUPPORTED_AUDIO_EXTENSIONS = {".wav", ".mp3", ".m4a", ".flac", ".ogg", ".webm"}
WHISPER_INITIAL_PROMPT = os.getenv(
    "WHISPER_INITIAL_PROMPT",
    (
        "Transkripsi percakapan code-switching Bahasa Indonesia, English, dan "
        "Arab transliterasi latin. Pertahankan istilah seperti uridu, akhi, "
        "ila Jeddah, min Jeddah ila Madinah, al-usbu' al-qadim, ghadan, "
        "rihlatan mubashirah, book flight, schedule, transport."
    ),
)

_WHISPER_MODEL = None


def load_progress():
    if os.path.exists(PROGRESS_FILE):
        with open(PROGRESS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_progress(progress):
    os.makedirs("log", exist_ok=True)
    with open(PROGRESS_FILE, "w", encoding="utf-8") as f:
        json.dump(progress, f, ensure_ascii=False, indent=2)


def get_whisper_model(model_name: str = WHISPER_MODEL_NAME):
    global _WHISPER_MODEL
    if _WHISPER_MODEL is None:
        print(f"Loading Whisper model '{model_name}'...")
        _WHISPER_MODEL = whisper.load_model(model_name)
    return _WHISPER_MODEL


def transcribe_audio(audio_path: str, model=None):
    model = model or get_whisper_model()
    try:
        result = model.transcribe(
            audio_path,
            fp16=False,
            task="transcribe",
            initial_prompt=WHISPER_INITIAL_PROMPT,
            condition_on_previous_text=False,
            temperature=0.0,
        )
        raw_text = result.get("text", "").strip()
        normalized_text = normalize_codeswitch_transcript(raw_text)
        return {
            "text": normalized_text or raw_text,
            "raw_text": raw_text,
            "language": result.get("language", "unknown"),
            "segments": result.get("segments", []),
        }
    except Exception as exc:
        print(f"[STT ERROR] {audio_path}: {exc}")
        return None


def iter_audio_files(audio_folder: str):
    root = Path(audio_folder)
    for subfolder in ["A", "B"]:
        folder_path = root / subfolder
        if not folder_path.exists():
            continue
        for audio_path in sorted(folder_path.rglob("*")):
            if audio_path.is_file() and audio_path.suffix.lower() in SUPPORTED_AUDIO_EXTENSIONS:
                yield audio_path


def run_stt_batch(audio_folder: str):
    model = get_whisper_model()
    progress = load_progress()
    audio_files = list(iter_audio_files(audio_folder))

    print(f"Total audio ditemukan: {len(audio_files)}")

    for audio_path in audio_files:
        key = str(audio_path)

        if progress.get(key) == "done":
            print(f"[SKIP] {audio_path.name}")
            continue

        print(f"[PROSES] {audio_path.name}...")
        result = transcribe_audio(str(audio_path), model)

        if result is None:
            print(f"[FAILED] {audio_path.name}")
            progress[key] = "failed"
        else:
            print(f"[DONE] {audio_path.name} | Lang: {result['language']}")
            print(f"       Teks: {result['text'][:80]}...")
            progress[key] = "done"

            transcript_dir = Path("data/corpus/transcripts")
            transcript_dir.mkdir(parents=True, exist_ok=True)
            transcript_file = transcript_dir / f"{audio_path.stem}.json"
            with open(transcript_file, "w", encoding="utf-8") as f:
                json.dump(result, f, ensure_ascii=False, indent=2)

        save_progress(progress)

    failed = [k for k, v in progress.items() if v == "failed"]
    done = [k for k, v in progress.items() if v == "done"]
    print(f"\nDone: {len(done)} | Failed: {len(failed)}")
    return progress
