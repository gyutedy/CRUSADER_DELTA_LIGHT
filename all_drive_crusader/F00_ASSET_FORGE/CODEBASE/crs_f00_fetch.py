#!/usr/bin/env python3
"""CRS F00 — FETCH

Télécharge les images d'un JSON fourni par Gemini, détecte le VRAI format
(png/jpeg/webp/svg) via les magic-bytes, les nomme selon la convention des deux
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
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

# UA descriptif CONFORME à la politique Wikimedia (un faux UA navigateur est
# considéré comme scraper -> 429). Voir meta.wikimedia.org/wiki/User-Agent_policy.
UA = (
    "CrusaderAssetForge/1.0 "
    "(https://github.com/gyutedy/CRUSADER_DELTA_LIGHT; crusader-asset-forge) "
    "python-urllib/3"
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
    head = data[:1024].lstrip()
    if head.startswith(b"<svg") or (head.startswith(b"<?xml") and b"<svg" in head):
        return "svg"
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


def fix_url(url: str) -> str:
    """Transforme une PAGE 'File:' Wikimedia en URL d'image directe.

    commons.wikimedia.org/wiki/File:X  ->  commons.wikimedia.org/wiki/Special:FilePath/X
    (Special:FilePath redirige 302 vers le vrai fichier sur upload.wikimedia.org)
    """
    m = re.match(
        r"https?://commons\.wikimedia\.org/wiki/(?:File|Fichier|Image|Datei):(.+)$",
        url,
    )
    if m:
        return "https://commons.wikimedia.org/wiki/Special:FilePath/" + m.group(1)
    return url


def resolve_commons(url: str) -> str:
    """Résout une page Commons en URL directe du CDN via l'API Wikimedia.

    commons.wikimedia.org/wiki/File:X
        -> upload.wikimedia.org/wikipedia/commons/....jpg  (CDN, non rate-limité)
    En cas d'échec, renvoie l'URL d'entrée (fix_url s'appliquera ensuite).
    """
    m = re.match(r"https?://commons\.wikimedia\.org/wiki/(.+)$", url)
    if not m:
        return url
    title = m.group(1)
    if not title.lower().startswith(("file:", "fichier:", "image:", "datei:")):
        # Special:FilePath/<name> ou autre -> redevient un titre File:
        if title.lower().startswith("special:filepath/"):
            title = "File:" + title.split("/", 1)[1]
        else:
            title = "File:" + title
    api = (
        "https://commons.wikimedia.org/w/api.php?action=query&format=json"
        "&prop=imageinfo&iiprop=url&titles="
    )
    try:
        req = urllib.request.Request(api + urllib.parse.quote(title), headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=30) as r:
            d = json.loads(r.read())
        for page in (d.get("query", {}).get("pages", {}) or {}).values():
            info = page.get("imageinfo")
            if info and info[0].get("url"):
                return info[0]["url"]
    except Exception as exc:  # noqa: BLE001
        print(f"[f00] resolve_commons échec ({str(exc)[:60]}) — fallback", flush=True)
    return url


def download(url: str, tries: int = 5) -> tuple[bytes | None, str]:
    """Télécharge une image avec retry sur 429/503 (rate-limit Wikimedia)."""
    if "commons.wikimedia.org" in url:
        url = resolve_commons(url)  # -> URL CDN directe si possible
        if "commons.wikimedia.org" in url:
            url = fix_url(url)       # fallback Special:FilePath
    headers = {
        "User-Agent": UA,
        "Referer": referer_of(url),
        "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9,fr;q=0.8",
    }
    last = ""
    for attempt in range(tries):
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data = r.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES:
                return None, f"trop volumineux (> {MAX_BYTES // (1024 * 1024)} Mo)"
            return data, ""
        except urllib.error.HTTPError as exc:
            last = f"HTTP {exc.code}"
            if exc.code in (429, 503) and attempt < tries - 1:
                wait = 6 * (attempt + 1)
                ra = exc.headers.get("Retry-After") if exc.headers else None
                if ra:
                    try:
                        wait = min(int(ra), 30)
                    except Exception:  # noqa: BLE001
                        pass
                print(f"[f00] {exc.code} rate-limit — pause {wait}s puis retry", flush=True)
                time.sleep(wait)
                continue
            return None, last
        except Exception as exc:  # noqa: BLE001
            last = str(exc)[:140] or "téléchargement échoué"
            if attempt < tries - 1:
                time.sleep(3)
                continue
            return None, last
    return None, last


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
        time.sleep(1.5)  # politesse anti rate-limit (Wikimedia 429)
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
