import os
import time
from typing import Any

from dotenv import load_dotenv
from google import genai

load_dotenv()

MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
RETRY_DELAY_SECONDS = int(os.getenv("GEMINI_RETRY_DELAY", "15"))
MAX_RETRIES = int(os.getenv("GEMINI_MAX_RETRIES", "2"))
LLM_FALLBACK_ENABLED = os.getenv("LLM_FALLBACK_ENABLED", "true").lower() == "true"

_client = None
_last_llm_status = {
    "used_fallback": False,
    "reason": None,
    "model": MODEL,
}

SYSTEM_PROMPTS = {
    "preserve": (
        "Kamu adalah asisten yang memahami percakapan code-switching antara "
        "Bahasa Indonesia, Inggris, dan Arab. Berikan respons yang tetap "
        "mempertahankan pola code-switching input bila memang ada. Jika ada "
        "kata Arab transliterasi latin seperti uridu, akhi, ila Jeddah, "
        "al-usbu' al-qadim, atau mubashirah, pahami itu sebagai bagian dari "
        "makna input. Jangan gunakan markdown, tanda bintang, atau formatting "
        "dekoratif pada jawaban."
    ),
    "indonesian": (
        "Kamu adalah asisten berbahasa Indonesia. Jawab HANYA dalam Bahasa "
        "Indonesia yang baik dan benar tanpa code-switching. Jika input "
        "mengandung transliterasi Arab latin, pahami maknanya lalu normalkan "
        "ke Bahasa Indonesia tanpa memakai markdown."
    ),
    "english": (
        "You are an English-speaking assistant. Respond ONLY in English by "
        "translating and answering the user's mixed-language input. If the "
        "input contains Arabic transliterated in Latin script, interpret it "
        "from context. Do not use markdown or decorative formatting."
    ),
}


def get_client():
    global _client
    if _client is None:
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            return None
        _client = genai.Client(api_key=api_key)
    return _client


def set_last_llm_status(used_fallback: bool, reason: str = None):
    global _last_llm_status
    _last_llm_status = {
        "used_fallback": used_fallback,
        "reason": reason,
        "model": MODEL,
    }


def get_last_llm_status():
    return dict(_last_llm_status)


def _extract_response_text(response: Any):
    direct_text = getattr(response, "text", None)
    if isinstance(direct_text, str) and direct_text.strip():
        return direct_text.strip()

    chunks = []
    for candidate in getattr(response, "candidates", []) or []:
        content = getattr(candidate, "content", None)
        for part in getattr(content, "parts", []) or []:
            part_text = getattr(part, "text", None)
            if isinstance(part_text, str) and part_text.strip():
                chunks.append(part_text.strip())

    if chunks:
        return "\n".join(chunks)
    return None


def summarize_llm_error(error: Exception | str):
    message = str(error).strip()
    lowered = message.lower()
    if "429" in lowered or "quota" in lowered or "resource_exhausted" in lowered:
        return "Quota Gemini habis atau limit request tercapai"
    if "api key" in lowered or "permission" in lowered or "forbidden" in lowered:
        return "API key atau izin akses Gemini bermasalah"
    if "safety" in lowered or "blocked" in lowered:
        return "Respons diblokir oleh safety filter Gemini"
    if "empty" in lowered:
        return "Gemini mengembalikan respons kosong"
    if len(message) > 160:
        return message[:157] + "..."
    return message or "Error Gemini tidak diketahui"


def build_fallback_response(transcript: str, mode: str, reason: str = None):
    transcript = (transcript or "").strip()
    if not transcript:
        return None

    if mode == "english":
        return (
            "I received your voice input, but the Gemini API is currently unavailable. "
            f"Transcript captured: {transcript}"
        )

    if mode == "preserve":
        response = (
            "Aku sudah menerima voice input kamu, tapi layanan LLM sedang tidak tersedia. "
            f"Teks yang berhasil ditangkap: {transcript}"
        )
    else:
        response = (
            "Saya sudah menerima masukan suara Anda, tetapi layanan LLM sedang tidak tersedia. "
            f"Teks yang berhasil ditangkap adalah: {transcript}"
        )

    if reason:
        response += f" Penyebab sementara: {reason}."
    return response


def generate_response(transcript: str, mode: str = "preserve") -> str:
    transcript = (transcript or "").strip()
    if not transcript:
        return None

    client = get_client()
    if client is None:
        print("[LLM ERROR] GEMINI_API_KEY tidak ditemukan.")
        reason = "API key Gemini tidak ditemukan"
        set_last_llm_status(True, reason)
        return build_fallback_response(transcript, mode, reason) if LLM_FALLBACK_ENABLED else None

    system_prompt = SYSTEM_PROMPTS.get(mode, "Kamu adalah asisten yang helpful.")
    full_prompt = (
        f"Instruksi sistem:\n{system_prompt}\n\n"
        f"Input pengguna:\n{transcript}\n\n"
        "Berikan jawaban yang singkat, jelas, dan relevan."
    )

    for attempt in range(MAX_RETRIES + 1):
        try:
            response = client.models.generate_content(
                model=MODEL,
                contents=full_prompt,
            )
            response_text = _extract_response_text(response)
            if response_text:
                set_last_llm_status(False, None)
                return response_text
            print("[LLM ERROR] Respons Gemini kosong.")
            reason = "Gemini mengembalikan respons kosong"
            set_last_llm_status(True, reason)
            return build_fallback_response(transcript, mode, reason) if LLM_FALLBACK_ENABLED else None

        except Exception as exc:
            error_text = str(exc).lower()
            is_retryable = any(token in error_text for token in ["429", "quota", "rate limit"])
            if is_retryable and attempt < MAX_RETRIES:
                wait_seconds = RETRY_DELAY_SECONDS * (attempt + 1)
                print(f"[RATE LIMIT] Menunggu {wait_seconds} detik sebelum retry...")
                time.sleep(wait_seconds)
                continue

            print(f"[LLM ERROR] {exc}")
            reason = summarize_llm_error(exc)
            set_last_llm_status(True, reason)
            return build_fallback_response(transcript, mode, reason) if LLM_FALLBACK_ENABLED else None

    return None
