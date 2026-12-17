#!/usr/bin/env python3
"""merge_timing.py — fusionne N timing.json de chunks en UN timing.json global.

Utilisé par la matrice F01B (GitHub Actions) : chaque job transcrit un chunk
audio en parallèle ; ce script recolle les morceaux en décalant les temps par
l'offset cumulé des chunks précédents (schéma crusader.timing.v1).

Usage:
    python merge_timing.py --dir /tmp/chunk_timings --fps 30 --out /tmp/f01b_out/timing.json

Les fichiers d'entrée doivent s'appeler chunk_<i>.json (i = 0..N-1).
L'offset du chunk i = somme des meta.duration_seconds des chunks 0..i-1.
"""
import argparse
import glob
import json
import os
import re


def to_frames(seconds: float, fps: int) -> int:
    return int(round(float(seconds) * fps))


def chunk_index(path: str) -> int:
    m = re.search(r"chunk_(\d+)\.json$", os.path.basename(path))
    return int(m.group(1)) if m else -1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    files = sorted(glob.glob(os.path.join(args.dir, "**", "chunk_*.json"), recursive=True),
                   key=chunk_index)
    # dédoublonne par index (artifact download imbrique les dossiers)
    seen, ordered = set(), []
    for f in files:
        i = chunk_index(f)
        if i >= 0 and i not in seen:
            seen.add(i)
            ordered.append((i, f))
    ordered.sort()

    if not ordered:
        raise SystemExit("AUCUN chunk_*.json trouvé dans " + args.dir)

    fps = args.fps
    words_out, segs_out = [], []
    offset = 0.0
    model = language = None
    lang_prob = None
    total_dur = 0.0

    for i, f in ordered:
        d = json.load(open(f, encoding="utf-8"))
        meta = d.get("meta", {})
        cdur = float(meta.get("duration_seconds") or 0.0)
        model = model or meta.get("model")
        language = language or meta.get("language")
        if lang_prob is None:
            lang_prob = meta.get("language_probability")
        total_dur += cdur

        for w in d.get("words", []):
            words_out.append({
                "word": w["word"],
                "start": round(float(w["start"]) + offset, 4),
                "end": round(float(w["end"]) + offset, 4),
                "start_frame": to_frames(float(w["start"]) + offset, fps),
                "end_frame": to_frames(float(w["end"]) + offset, fps),
                "probability": w.get("probability", 0.0),
                "is_strong": bool(w.get("is_strong", False)),
            })
        for s in d.get("segments", []):
            seg_words = [{
                "word": w["word"],
                "start": round(float(w["start"]) + offset, 4),
                "end": round(float(w["end"]) + offset, 4),
                "start_frame": to_frames(float(w["start"]) + offset, fps),
                "end_frame": to_frames(float(w["end"]) + offset, fps),
                "probability": w.get("probability", 0.0),
                "is_strong": bool(w.get("is_strong", False)),
            } for w in s.get("words", [])]
            segs_out.append({
                "id": len(segs_out),
                "text": s.get("text", ""),
                "start": round(float(s["start"]) + offset, 4),
                "end": round(float(s["end"]) + offset, 4),
                "start_frame": to_frames(float(s["start"]) + offset, fps),
                "end_frame": to_frames(float(s["end"]) + offset, fps),
                "words": seg_words,
            })

        offset += cdur

    strong = sum(1 for w in words_out if w["is_strong"])
    timing = {
        "schema_version": "crusader.timing.v1",
        "meta": {
            "fps": fps,
            "duration_seconds": round(total_dur, 4),
            "total_frames": to_frames(total_dur, fps),
            "model": model,
            "language": language,
            "language_probability": lang_prob,
            "word_count": len(words_out),
            "strong_word_count": strong,
            "chunks": len(ordered),
        },
        "words": words_out,
        "segments": segs_out,
    }

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(timing, fh, ensure_ascii=False, indent=2)
    print(f"[merge] {len(ordered)} chunks -> {len(words_out)} mots, "
          f"{len(segs_out)} segments, {timing['meta']['total_frames']} frames @ {fps}fps -> {args.out}")


if __name__ == "__main__":
    main()
