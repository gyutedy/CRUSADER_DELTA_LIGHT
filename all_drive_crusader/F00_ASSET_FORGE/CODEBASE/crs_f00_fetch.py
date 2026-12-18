#!/usr/bin/env python3
"""CRS F00 — FETCH

Télécharge les images d'un JSON fourni par Gemini, détecte le VRAI format
(png/jpeg/webp) via les magic-bytes, les nomme selon la convention des deux
moteurs (F02 viewer + F03 SIGISMUND) :

    MM_SS_mmm.<ext>      ex: 00_13_300.jpg

puis écrit manifest.json + report.json et fabrique un zip {project}_assets.zip.

Entrée (request.json) :
{
  "project": "tornades",
  "images": [
    {"name": "00_00_270", "url": "https://.../x.jpg"},
    {"name": "00_13_300", "url": "https://.../y.png"}
  ]
}

Sortie (dans --out) :
  images/00_00_270.jpg  ...
  manifest.json  (name, file, url, format, bytes)
  report.json    (requested, downloaded, missing[{name,url,reason}], total_bytes)
  {project}_assets.zip

Le script N'ÉCHOUE PAS si un lien est mort : il le met dans report.json.
Il n'échoue que si le JSON d'entrée est illisible.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import zipfile

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
NAME_RE = re.compile(r"^\d{2}_\d{2}_\d{3}$")
MAX_BYTES = 40 * 1024 * 1024  # 40 Mo par image max


def sniff(data: bytes) -> str | None:
    """Devine le format réel à partir des magic-bytes."""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:3] == b"\xff\xd8\xff":
        return "jpg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if data[4:12] in (b"ftypavif", b"ftypavis"):
        return "avif"
    return None


def base_name(name: str) -> str:
    """Retire chemin + extension éventuelle -> garde le MM_SS_mmm."""
    b = (name or "").strip().replace("\\", "/").split("/")[-1]
    return os.path.splitext(b)[0]


# Clés tolérées pour repérer l'URL et le nom dans un item quelconque de Gemini.
_ITEM_URL_KEYS = (
    "url", "lien", "link", "image_url", "imageUrl", "image", "src",
    "href", "download", "source", "file_url",
)
_ITEM_NAME_KEYS = (
    "name", "nom", "filename", "file_name", "file", "fichier", "id",
    "timestamp", "time", "ts", "scene", "scene_id", "label",
)
_LIST_KEYS = ("images", "assets", "results", "items", "scenes", "shots", "medias", "data", "liens", "links")


def _first(d: dict, keys: tuple) -> str:
    for k in keys:
        if k in d and str(d[k]).strip():
            return str(d[k]).strip()
    return ""


def _find_list(spec):
    """Trouve la liste d'images quelle que soit la forme du JSON Gemini."""
    if isinstance(spec, list):
        return spec
    if isinstance(spec, dict):
        for k in _LIST_KEYS:
            v = spec.get(k)
            if isinstance(v, list):
                return v
        lists = [v for v in spec.values() if isinstance(v, list)]
        if len(lists) == 1:
            return lists[0]
    return []


def normalize(spec) -> tuple[str, list[dict]]:
    """Normalise n'importe quel JSON Gemini -> (project, [{name,url}]).

    Accepte : liste nue, ou dict avec images/assets/results/items/scenes/shots…
    Chaque item : string (URL) ou dict avec url/lien/image/src… et name/id/scene…
    """
    project = "assets"
    if isinstance(spec, dict):
        project = str(
            spec.get("project") or spec.get("titre") or spec.get("title") or "assets"
        ).strip() or "assets"
    out: list[dict] = []
    for i, it in enumerate(_find_list(spec)):
        if isinstance(it, str):
            url, name = it.strip(), ""
        elif isinstance(it, dict):
            url = _first(it, _ITEM_URL_KEYS)
            name = _first(it, _ITEM_NAME_KEYS)
        else:
            continue
        if not url.lower().startswith("http"):
            continue
        base = base_name(name) if name else os.path.splitext(
            os.path.basename(urllib.parse.urlparse(url).path)
        )[0]
        if not base:
            base = f"scene_{i + 1:03d}"
        out.append({"name": base, "url": url})
    return project, out


def referer_of(url: str) -> str:
    m = re.match(r"^(https?://[^/]+)", url)
    return (m.group(1) + "/") if m else ""


def download(url: str) -> tuple[bytes | None, str]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": UA,
            "Referer": referer_of(url),
            "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9,fr;q=0.8",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = r.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            return None, f"trop volumineux (> {MAX_BYTES // (1024 * 1024)} Mo)"
        return data, ""
    except urllib.error.HTTPError as exc:
        return None, f"HTTP {exc.code}"
    except Exception as exc:  # noqa: BLE001
        return None, str(exc)[:140] or "téléchargement échoué"


def main() -> None:
    ap = argparse.ArgumentParser(description="F00 fetch images -> zip")
    ap.add_argument("--in", dest="inp", required=True)
    ap.add_argument("--out", dest="out", required=True)
    a = ap.parse_args()

    with open(a.inp, encoding="utf-8") as f:
        spec = json.load(f)

    project, images = normalize(spec)
    if not images:
        print("[f00] ERREUR: aucune image (URL http) trouvée dans le JSON", flush=True)
        sys.exit(1)
    print(f"[f00] JSON compris : projet='{project}' · {len(images)} images", flush=True)

    imgdir = os.path.join(a.out, "images")
    os.makedirs(imgdir, exist_ok=True)

    manifest: list[dict] = []
    missing: list[dict] = []
    for it in images:
        name = base_name(str(it.get("name", "")))
        url = str(it.get("url", "")).strip()
        if not url:
            missing.append({"name": name, "url": url, "reason": "url vide"})
            continue
        if not NAME_RE.match(name):
            print(f"[f00] nom non conforme MM_SS_mmm: {name!r} (gardé tel quel)", flush=True)
        data, err = download(url)
        if not data:
            missing.append({"name": name, "url": url, "reason": err or "téléchargement échoué"})
            print(f"[f00] KO  {name}: {err}", flush=True)
            continue
        fmt = sniff(data)
        if not fmt:
            missing.append({"name": name, "url": url, "reason": "pas une image (page HTML/erreur ?)"})
            print(f"[f00] KO  {name}: pas une image", flush=True)
            continue
        fn = f"{name}.{fmt}"
        with open(os.path.join(imgdir, fn), "wb") as f:
            f.write(data)
        entry = {"name": name, "file": fn, "url": url, "format": fmt, "bytes": len(data)}
        manifest.append(entry)
        print(f"[f00] OK  {fn} ({len(data) // 1024} Ko)", flush=True)

    report = {
        "project": project,
        "requested": len(images),
        "downloaded": len(manifest),
        "missing": missing,
        "total_bytes": sum(e["bytes"] for e in manifest),
    }
    man_obj = {"project": project, "images": manifest}
    with open(os.path.join(a.out, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(man_obj, f, ensure_ascii=False, indent=2)
    with open(os.path.join(a.out, "report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    zpath = os.path.join(a.out, f"{project}_assets.zip")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for e in manifest:
            z.write(os.path.join(imgdir, e["file"]), arcname=f"images/{e['file']}")
        z.writestr("manifest.json", json.dumps(man_obj, ensure_ascii=False, indent=2))
        z.writestr("report.json", json.dumps(report, ensure_ascii=False, indent=2))

    print(
        f"[f00] DONE {len(manifest)}/{len(images)} images · "
        f"zip={os.path.basename(zpath)} ({os.path.getsize(zpath) // 1024} Ko)",
        flush=True,
    )
    if missing:
        print(f"[f00] MANQUANTS: {len(missing)}", flush=True)
        for m in missing:
            print(f"   - {m['name']}: {m['reason']}", flush=True)


if __name__ == "__main__":
    main()
