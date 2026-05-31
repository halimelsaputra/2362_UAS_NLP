import shutil
import subprocess
import tempfile
from pathlib import Path

from gtts import gTTS


def load_tts_model():
    return {"engine": "gtts", "language": "id"}


def get_audio_media_type(audio_path: str) -> str:
    suffix = Path(audio_path).suffix.lower()
    if suffix == ".wav":
        return "audio/wav"
    if suffix == ".mp3":
        return "audio/mpeg"
    return "application/octet-stream"


def _convert_mp3_to_wav(input_path: Path, output_path: Path):
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-i", str(input_path),
            "-ar", "22050",
            "-ac", "1",
            "-c:a", "pcm_s16le",
            str(output_path),
        ],
        check=True,
        capture_output=True,
    )


def synthesize_speech(text: str, output_path: str, tts_model=None) -> str:
    text = (text or "").strip()
    if not text:
        print("[TTS ERROR] Teks kosong, audio tidak dibuat.")
        return None

    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3", dir=output.parent) as temp_file:
        temp_mp3 = Path(temp_file.name)

    try:
        language = (tts_model or {}).get("language", "id") if isinstance(tts_model, dict) else "id"
        gTTS(text=text, lang=language, slow=False).save(str(temp_mp3))

        suffix = output.suffix.lower()
        if suffix == ".wav":
            try:
                _convert_mp3_to_wav(temp_mp3, output)
                temp_mp3.unlink(missing_ok=True)
                final_output = output
            except FileNotFoundError:
                final_output = output.with_suffix(".mp3")
                shutil.move(str(temp_mp3), str(final_output))
                print("[TTS WARNING] ffmpeg tidak ditemukan. Fallback ke MP3.")
            except subprocess.CalledProcessError as exc:
                final_output = output.with_suffix(".mp3")
                shutil.move(str(temp_mp3), str(final_output))
                print(f"[TTS WARNING] Konversi ke WAV gagal. Fallback ke MP3: {exc}")
        elif suffix == ".mp3":
            final_output = output
            shutil.move(str(temp_mp3), str(final_output))
        else:
            final_output = output.with_suffix(".mp3")
            shutil.move(str(temp_mp3), str(final_output))

        print(f"[TTS] Audio disimpan: {final_output}")
        return str(final_output)
    except Exception as exc:
        temp_mp3.unlink(missing_ok=True)
        print(f"[TTS ERROR] {exc}")
        return None


def synthesize_by_segments(segments: list, output_path: str, tts_model=None) -> str:
    temp_dir = Path("temp")
    temp_dir.mkdir(exist_ok=True)
    temp_files = []

    for i, seg in enumerate(segments):
        temp_path = temp_dir / f"seg_{i}.mp3"
        result = synthesize_speech(seg["text"], str(temp_path), tts_model)
        if result:
            temp_files.append(Path(result))

    if not temp_files:
        return None

    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    merged_mp3 = output if output.suffix.lower() == ".mp3" else output.with_suffix(".merged.mp3")

    if len(temp_files) == 1:
        shutil.copy(str(temp_files[0]), str(merged_mp3))
    else:
        list_file = temp_dir / "filelist.txt"
        with open(list_file, "w", encoding="utf-8") as f:
            for tf in temp_files:
                f.write(f"file '{tf.resolve()}'\n")
        subprocess.run(
            [
                "ffmpeg", "-y", "-f", "concat",
                "-safe", "0", "-i", str(list_file),
                "-c", "copy", str(merged_mp3),
            ],
            check=True,
            capture_output=True,
        )

    for tf in temp_files:
        tf.unlink(missing_ok=True)

    if output.suffix.lower() == ".wav":
        try:
            _convert_mp3_to_wav(merged_mp3, output)
            merged_mp3.unlink(missing_ok=True)
            final_output = output
        except (FileNotFoundError, subprocess.CalledProcessError):
            final_output = output.with_suffix(".mp3")
            shutil.move(str(merged_mp3), str(final_output))
    else:
        final_output = merged_mp3 if output.suffix.lower() == ".mp3" else output.with_suffix(".mp3")
        if merged_mp3 != final_output:
            shutil.move(str(merged_mp3), str(final_output))

    print(f"[TTS] Final audio: {final_output}")
    return str(final_output)
