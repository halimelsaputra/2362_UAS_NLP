import json
import os
import re
import subprocess
from pathlib import Path

PROGRESS_FILE = "log/progress.json"
ARABIC_WORDS = {
    "ana", "antum", "akhi", "ukhti", "hal", "uridu", "ila", "min",
    "wa", "afdal", "ghadan", "gadan", "qadim", "kadim", "usbu",
    "usbuan", "usbu'", "rihlah", "rihlah", "rihlatan", "mubashirah",
    "mubashiroh", "mubasiroh", "jazakallah", "insyaallah", "alhamdulillah",
    "bismillah", "subhanallah", "mashaallah", "masyaallah",
    "allah", "barakallah", "umrah", "hajj", "jeddah", "makkah",
    "madinah", "ramadan", "eid", "shalat", "dua",
}
ENGLISH_WORDS = {
    "the", "is", "are", "was", "were", "have", "has", "will",
    "can", "could", "would", "should", "this", "that", "with",
    "book", "flight", "schedule", "detail", "prepare", "document",
    "documents", "simple", "include", "visit", "fasting", "travel",
    "package", "visa", "hotel", "why", "how", "what", "when", "where",
    "explain", "answer", "please", "guide", "from", "departure",
    "specific", "dates", "direct", "transport", "arrange",
}

CODE_SWITCH_NORMALIZATION_RULES = [
    (r"\buri\s+du\b", "uridu"),
    (r"\bori\s+dubuqflag\b", "uridu book flight"),
    (r"\b(book|buk|buku|bukti|flyg|fly|flags|flag)\b", None),
    (r"\bilaj(?:i|e|a)?d(?:a|ah|ah)\b", "ila Jeddah"),
    (r"\bila\s+j(?:e|a)dd?ah\b", "ila Jeddah"),
    (r"\bul[- ]?usbu(?:['’]?\w+)?\b", "al-usbu'"),
    (r"\bal[- ]?usbu(?:['’]?\w+)?\b", "al-usbu'"),
    (r"\ban[- ]?kadim\b", "al-qadim"),
    (r"\bal[- ]?(q|k)adim\b", "al-qadim"),
    (r"\bmubasi?ro?h?\b", "mubashirah"),
    (r"\bmubassi?ruh\b", "mubashirah"),
    (r"\bh(?:l|al)atan\b", "rihlatan"),
    (r"\bwarih?\b", "wa"),
    (r"\bske?d(?:u|o)l\b", "schedule"),
    (r"\bajidah\b", "ajid"),
    (r"\bafdol[a]?\b", "afdal"),
]

BOOK_FLIGHT_VARIANTS = {"book", "buk", "buku", "bukti"}
FLIGHT_VARIANTS = {"flight", "fly", "flyg", "flags", "flag", "frayk"}


def repair_audio_ffmpeg(input_path: str, output_path: str = None) -> str:
    """Repair audio rusak menggunakan FFmpeg."""
    if output_path is None:
        input_file = Path(input_path)
        output_path = str(input_file.parent / f"{input_file.stem}_fixed.wav")

    try:
        subprocess.run(
            [
                "ffmpeg", "-y",
                "-i", input_path,
                "-ar", "16000",
                "-ac", "1",
                "-c:a", "pcm_s16le",
                output_path,
            ],
            check=True,
            capture_output=True,
        )
        print(f"[REPAIR OK] {Path(input_path).name} -> {Path(output_path).name}")
        return output_path
    except FileNotFoundError:
        print("[REPAIR FAILED] ffmpeg tidak ditemukan di PATH.")
        return None
    except subprocess.CalledProcessError as exc:
        print(f"[REPAIR FAILED] {Path(input_path).name}: {exc.stderr.decode()}")
        return None


def repair_failed_audios():
    """Repair semua audio yang statusnya 'failed' di progress.json."""
    if not os.path.exists(PROGRESS_FILE):
        print("Tidak ada progress file ditemukan.")
        return

    with open(PROGRESS_FILE, "r", encoding="utf-8") as f:
        progress = json.load(f)

    failed = [k for k, v in progress.items() if v == "failed"]

    if not failed:
        print("Tidak ada audio yang failed.")
        return

    print(f"Ditemukan {len(failed)} audio failed. Memulai repair...")

    repaired = []
    for audio_path in failed:
        fixed_path = repair_audio_ffmpeg(audio_path)
        if fixed_path:
            progress[fixed_path] = "pending"
            progress[audio_path] = "repaired"
            repaired.append(fixed_path)

    with open(PROGRESS_FILE, "w", encoding="utf-8") as f:
        json.dump(progress, f, ensure_ascii=False, indent=2)

    print(f"\nBerhasil direpair: {len(repaired)} audio")
    print("Jalankan pipeline lagi untuk memproses audio yang sudah direpair.")


def detect_word_language(word: str) -> str:
    cleaned_word = re.sub(r"(^[^\w]+|[^\w]+$)", "", word.lower())
    if not cleaned_word:
        return "id"

    if cleaned_word in ARABIC_WORDS:
        return "ar"
    if cleaned_word in ENGLISH_WORDS or cleaned_word.endswith(("ing", "tion")):
        return "en"
    return "id"


def normalize_codeswitch_transcript(text: str) -> str:
    text = re.sub(r"\s+", " ", (text or "").strip())
    if not text:
        return ""

    words = text.split()
    normalized_words = []
    index = 0

    while index < len(words):
        current = re.sub(r"(^[^\w]+|[^\w]+$)", "", words[index].lower())
        next_word = ""
        if index + 1 < len(words):
            next_word = re.sub(r"(^[^\w]+|[^\w]+$)", "", words[index + 1].lower())

        if current in BOOK_FLIGHT_VARIANTS and next_word in FLIGHT_VARIANTS:
            normalized_words.append("book flight")
            index += 2
            continue

        normalized_words.append(words[index])
        index += 1

    normalized = " ".join(normalized_words)

    for pattern, replacement in CODE_SWITCH_NORMALIZATION_RULES:
        if replacement is None:
            continue
        normalized = re.sub(pattern, replacement, normalized, flags=re.IGNORECASE)

    normalized = re.sub(r"\bya,\s*aku\s+uridu\b", "Ya, aku uridu", normalized, flags=re.IGNORECASE)
    normalized = re.sub(r"'+", "'", normalized)
    normalized = re.sub(r"\s+([?.!,])", r"\1", normalized)
    normalized = re.sub(r"\s+", " ", normalized).strip()

    if normalized:
        normalized = normalized[0].upper() + normalized[1:]
    return normalized


def detect_language_segments(text: str) -> list:
    """Deteksi segmen bahasa dari teks code-switching."""
    text = (text or "").strip()
    if not text:
        return []

    segments = []
    current_lang = None
    current_segment = []

    for word in text.split():
        lang = detect_word_language(word)
        if current_lang is None:
            current_lang = lang

        if lang != current_lang and current_segment:
            segments.append({"lang": current_lang, "text": " ".join(current_segment)})
            current_segment = []

        current_lang = lang
        current_segment.append(word)

    if current_segment:
        segments.append({"lang": current_lang, "text": " ".join(current_segment)})

    return segments
