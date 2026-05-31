import json
import os
import time
from pathlib import Path

from app.llm import generate_response
from app.stt import run_stt_batch
from app.tts import load_tts_model, synthesize_speech
from app.utils import detect_language_segments, repair_failed_audios

AUDIO_FOLDER = "Audio_NLP"
RESULTS_FILE = "log/pipeline_results.json"


def load_results():
    if not os.path.exists(RESULTS_FILE):
        return []
    with open(RESULTS_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_results(results):
    os.makedirs(Path(RESULTS_FILE).parent, exist_ok=True)
    with open(RESULTS_FILE, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)


def run_full_pipeline():
    print("=" * 60)
    print("PIPELINE: Speech-to-Speech Code-Switching System")
    print("=" * 60)

    print("\n[TAHAP 1] Speech-to-Text (Whisper)...")
    run_stt_batch(AUDIO_FOLDER)

    print("\n[TAHAP 2] LLM + TTS...")
    tts_model = load_tts_model()

    transcript_dir = Path("data/corpus/transcripts")
    results = load_results()
    processed_names = {result["audio"] for result in results}

    for transcript_file in sorted(transcript_dir.glob("*.json")):
        audio_name = transcript_file.stem

        if audio_name in processed_names:
            print(f"[SKIP] {audio_name}")
            continue

        print(f"\n[PROSES] {audio_name}")

        with open(transcript_file, "r", encoding="utf-8") as f:
            transcript_data = json.load(f)

        text = transcript_data.get("text", "")
        language = transcript_data.get("language", "unknown")
        segments = detect_language_segments(text)

        result_entry = {
            "audio": audio_name,
            "stt_text": text,
            "language_detected": language,
            "segments": segments,
            "llm_preserve": None,
            "llm_indonesian": None,
            "tts_output": None,
            "error": None,
        }

        if not text.strip():
            print(f"[SKIP] Teks kosong untuk {audio_name}")
            result_entry["error"] = "Empty transcript"
            results.append(result_entry)
            save_results(results)
            continue

        print(f"  STT: {text[:80]}...")
        print(f"  Lang: {language} | Segmen: {len(segments)}")

        errors = []
        for index, mode in enumerate(["preserve", "indonesian"]):
            print(f"  [LLM/{mode}] Generating...")
            response = generate_response(text, mode=mode)
            if response:
                result_entry[f"llm_{mode}"] = response
                print(f"  -> {response[:80]}...")
            else:
                errors.append(f"LLM {mode} failed")

            if index == 0:
                time.sleep(2)

        tts_text = result_entry["llm_indonesian"] or result_entry["llm_preserve"] or text
        output_audio = f"data/corpus/audio/{audio_name}_response.wav"
        tts_result = synthesize_speech(tts_text, output_audio, tts_model)
        result_entry["tts_output"] = tts_result

        if not tts_result:
            errors.append("TTS failed")

        result_entry["error"] = "; ".join(errors) if errors else None
        results.append(result_entry)
        save_results(results)

    print("\n" + "=" * 60)
    print(f"PIPELINE SELESAI: {len(results)} audio diproses")
    print("=" * 60)
    return results


def repair_and_retry():
    """Repair audio failed lalu jalankan pipeline lagi."""
    print("\n[REPAIR] Memperbaiki audio yang failed...")
    repair_failed_audios()
    print("\n[RETRY] Menjalankan pipeline ulang...")
    run_full_pipeline()


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "repair":
        repair_and_retry()
    else:
        run_full_pipeline()
