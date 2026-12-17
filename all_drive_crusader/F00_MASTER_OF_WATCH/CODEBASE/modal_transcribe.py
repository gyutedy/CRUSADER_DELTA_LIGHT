#!/usr/bin/env python3
"""modal_transcribe.py — Whisper sur Modal (frégate F01B CRUSADER).

App Modal séparée `crusader-transcribe`, appelée par le bot F00 via
    modal.Function.from_name("crusader-transcribe", "transcribe_upload").remote(...)

Produit le MÊME `timing.json` que `crs_f01_grimaldus.py` (schéma crusader.timing.v1) :
  meta{ fps, duration_seconds, total_frames, model, language, ... }
  words[]   { word, start, end, start_frame, end_frame, probability, is_strong }
  segments[] { id, text, start, end, start_frame, end_frame, words[] }

Moteur : faster-whisper (CPU int8 par défaut ; GPU si WHISPER_GPU=T4/A10G).
Aucun secret en clair. Le bot se charge d'écrire timing.json dans le repo.
"""
from __future__ import annotations

import os
import sys

import modal

APP_NAME = "crusader-whisper"
DEFAULT_MODEL = os.environ.get("WHISPER_MODEL", "medium")
GPU_TYPE = os.environ.get("WHISPER_GPU", "cpu").strip()

# ─── Mots de liaison FR à ne pas marquer comme forts (copié de crs_f01_grimaldus.py)
FR_STOPWORDS = {
    "le", "la", "les", "un", "une", "des", "du", "de", "d", "l",
    "je", "tu", "il", "elle", "nous", "vous", "ils", "elles",
    "et", "ou", "mais", "donc", "or", "ni", "car",
    "que", "qui", "quoi", "dont", "où",
    "à", "au", "aux", "en", "sur", "sous", "dans", "par", "pour",
    "avec", "sans", "entre", "vers", "chez", "dès",
    "est", "sont", "était", "ont", "a", "ai", "as",
    "ce", "cet", "cette", "ces", "mon", "ton", "son", "ma", "ta", "sa",
    "se", "si", "ne", "pas", "plus", "très", "bien", "aussi",
    "c", "j", "m", "n", "s", "t", "y",
}


def to_frames(seconds: float, fps: int) -> int:
    return int(round(float(seconds) * fps))


def is_strong_word(word: str, duration: float, avg_duration: float) -> bool:
    clean = word.strip("[].,!?;:\"'«»…-").lower()
    if word.startswith("[") and word.endswith("]"):
        return True
    if word.isupper() and len(word) > 1:
        return True
    if avg_duration > 0 and duration > avg_duration * 1.8:
        return True
    if len(clean) >= 7 and clean not in FR_STOPWORDS:
        return True
    return False


# ─── Image Modal (faster-whisper + ffmpeg) ───────────────────────────────────
_GPU_KWARGS = {} if GPU_TYPE.lower() in ("", "cpu", "none", "auto") else {"gpu": GPU_TYPE}


def _download_model():
    from faster_whisper import WhisperModel

    WhisperModel(DEFAULT_MODEL, device="cpu", compute_type="int8")


image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("ffmpeg")
    .pip_install("faster-whisper", "requests")
    .run_function(_download_model, timeout=900)
)

app = modal.App(APP_NAME)

_model = None


def _get_model(name: str):
    global _model
    if _model is None:
        from faster_whisper import WhisperModel
        try:
            import ctranslate2

            device = "cuda" if ctranslate2.get_cuda_device_count() > 0 else "cpu"
        except Exception:  # noqa: BLE001
            device = "cpu"
        compute = "float16" if device == "cuda" else "int8"
        _model = WhisperModel(name, device=device, compute_type=compute)
    return _model


def _load_wav_np(path: str):
    """Décode l'audio en WAV mono 16 kHz via ffmpeg puis en tableau numpy float32.

    Contourne PyAV (decode_audio de faster-whisper) qui plante selon la version d'av.
    """
    import subprocess
    import wave

    import numpy as np

    wav = "/tmp/_f01b_decode.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-i", path, "-ac", "1", "-ar", "16000", "-f", "wav", wav],
        check=True, capture_output=True,
    )
    with wave.open(wav, "rb") as w:
        frames = w.readframes(w.getnframes())
    return np.frombuffer(frames, np.int16).astype(np.float32) / 32768.0


def build_timing(audio_path: str, model_size: str, fps: int, language: str | None = None) -> dict:
    """Cœur de F01B : Whisper word-level -> timing.json (schéma crusader.timing.v1)."""
    model = _get_model(model_size)
    audio = _load_wav_np(audio_path)   # tableau numpy -> pas de décodage PyAV
    segments_iter, info = model.transcribe(
        audio,
        language=language,        # None = auto-détection
        word_timestamps=True,     # OBLIGATOIRE : timing mot par mot
        vad_filter=True,
        vad_parameters=dict(min_silence_duration_ms=300),
    )

    duration_sec = float(info.duration)
    total_frames = to_frames(duration_sec, fps)

    all_segments, all_words = [], []
    for seg in segments_iter:
        seg_words = []
        if seg.words:
            for w in seg.words:
                seg_words.append({
                    "word": w.word.strip(),
                    "start": float(round(float(w.start), 4)),
                    "end": float(round(float(w.end), 4)),
                    "probability": float(round(float(w.probability), 4)),
                })
        all_segments.append({
            "id": len(all_segments),
            "text": seg.text.strip(),
            "start": float(round(float(seg.start), 4)),
            "end": float(round(float(seg.end), 4)),
            "start_frame": to_frames(seg.start, fps),
            "end_frame": to_frames(seg.end, fps),
            "words": seg_words,
        })
        all_words.extend(seg_words)

    durations = [w["end"] - w["start"] for w in all_words if w["end"] > w["start"]]
    avg = (sum(durations) / len(durations)) if durations else 0.0

    def enrich(w):
        return {
            "word": w["word"],
            "start": w["start"],
            "end": w["end"],
            "start_frame": to_frames(w["start"], fps),
            "end_frame": to_frames(w["end"], fps),
            "probability": w["probability"],
            "is_strong": is_strong_word(w["word"], w["end"] - w["start"], avg),
        }

    words = [enrich(w) for w in all_words]
    for seg in all_segments:
        seg["words"] = [enrich(w) for w in seg["words"]]

    strong_count = sum(1 for w in words if w["is_strong"])

    return {
        "schema_version": "crusader.timing.v1",
        "meta": {
            "fps": fps,
            "duration_seconds": float(round(duration_sec, 4)),
            "total_frames": total_frames,
            "audio_path": os.path.basename(audio_path),
            "model": model_size,
            "language": info.language,
            "language_probability": round(float(info.language_probability), 4),
            "word_count": len(words),
            "strong_word_count": strong_count,
        },
        "words": words,
        "segments": all_segments,
    }


# ─── Fonctions exposées à Modal ──────────────────────────────────────────────
@app.function(image=image, timeout=3600, cpu=2.0, memory=4096, **_GPU_KWARGS)
def transcribe_path(audio_path: str, model: str = DEFAULT_MODEL, fps: int = 30,
                    language: str | None = None) -> dict:
    """Transcrit un fichier DÉJÀ présent dans un Volume partagé (ex: /data/audio_clean.mp3)."""
    os.makedirs("/tmp/f01b", exist_ok=True)
    if not os.path.isfile(audio_path):
        return {"ok": False, "error": f"audio introuvable : {audio_path}"}
    timing = build_timing(audio_path, model, fps, language)
    return {"ok": True, "timing": timing}


@app.function(image=image, timeout=3600, cpu=2.0, memory=4096, **_GPU_KWARGS)
def transcribe_upload(data_b64: str, filename: str = "audio_clean.mp3",
                      model: str = DEFAULT_MODEL, fps: int = 30,
                      language: str | None = None) -> dict:
    """Reçoit l'audio en base64 (envoyé par le bot), transcrit, rend timing.json."""
    import base64
    import tempfile

    os.makedirs("/tmp/f01b", exist_ok=True)
    dest = os.path.join("/tmp/f01b", os.path.basename(filename) or "audio_clean.mp3")
    with open(dest, "wb") as fh:
        fh.write(base64.b64decode(data_b64))
    timing = build_timing(dest, model, fps, language)
    print(f"[transcribe_upload] OK {len(timing['words'])} mots / "
          f"{len(timing['segments'])} segments / {timing['meta']['total_frames']} frames", flush=True)
    return {"ok": True, "timing": timing}


@app.function(image=image, timeout=3600, cpu=2.0, memory=4096, **_GPU_KWARGS)
def transcribe_url(url: str, model: str = DEFAULT_MODEL, fps: int = 30,
                   language: str | None = None, bearer: str = "") -> dict:
    """Télécharge l'audio depuis une URL (release) puis transcrit. `bearer` = token GitHub si privé."""
    import urllib.request

    os.makedirs("/tmp/f01b", exist_ok=True)
    dest = "/tmp/f01b/audio_clean.mp3"
    req = urllib.request.Request(url)
    if bearer:
        req.add_header("Authorization", f"token {bearer}")
    with urllib.request.urlopen(req, timeout=300) as r, open(dest, "wb") as fh:
        fh.write(r.read())
    timing = build_timing(dest, model, fps, language)
    return {"ok": True, "timing": timing}


@app.function(image=image, timeout=300)
def warmup() -> dict:
    """Préchauffe le modèle (cold start)."""
    _get_model(DEFAULT_MODEL)
    return {"ok": True, "model": DEFAULT_MODEL, "gpu": GPU_TYPE or "cpu"}

# build-marker: 1797504619 numpy-path

# build-marker: 1797504732

# build-marker: 1797505199
