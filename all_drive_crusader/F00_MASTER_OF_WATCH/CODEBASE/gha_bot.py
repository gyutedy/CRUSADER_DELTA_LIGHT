#!/usr/bin/env python3
"""gha_bot.py — bot Telegram CRUSADER exécuté par GitHub Actions, sans Modal.

Poll getUpdates, exécute les commandes, dispatche les frégates et livre les
résultats via les GitHub Releases créés par les workflows. L'état (offset, gate,
run en cours, JSON F00) vit dans un fichier JSON du repo, jamais les secrets.
"""
from __future__ import annotations

import io
import json
import os
import time
import zipfile
from datetime import datetime, timezone

import httpx

from github_actions import GithubActions, human_status

CONFIG_PATH = "F00_MASTER_OF_WATCH/OUT/bot_config.json"
DEFAULT_REPO = "gyutedy/CRUSADER_DELTA_LIGHT"
TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
ALLOWED = os.environ.get("TELEGRAM_ALLOWED_USER_ID", "")
API = f"https://api.telegram.org/bot{TOKEN}"


def tg(method: str, params: dict | None = None, timeout: int = 30) -> dict:
    try:
        with httpx.Client(timeout=timeout) as c:
            r = c.post(f"{API}/{method}", json=params or {})
            return r.json()
    except Exception as exc:  # noqa: BLE001
        print(f"[tg] {method}: {exc!r}", flush=True)
        return {}


def send(chat_id: int, text: str) -> None:
    print(f"[tg] -> {str(text)[:140]}", flush=True)
    body = str(text)[:3900]
    base = {"chat_id": chat_id, "text": body, "disable_web_page_preview": True}
    try:
        with httpx.Client(timeout=20) as c:
            if "http" in body:
                c.post(f"{API}/sendMessage", json=base)
                return
            r = c.post(f"{API}/sendMessage", json={**base, "parse_mode": "Markdown"})
            ok = False
            try:
                ok = bool(r.json().get("ok"))
            except Exception:  # noqa: BLE001
                pass
            if not ok:
                c.post(f"{API}/sendMessage", json=base)
    except Exception as exc:  # noqa: BLE001
        print("[tg] sendMessage:", exc, flush=True)


def send_doc(chat_id: int, filename: str, data: bytes, caption: str = "") -> None:
    fields = {"chat_id": str(chat_id)}
    if caption:
        fields["caption"] = caption[:1000]
    try:
        with httpx.Client(timeout=180) as c:
            c.post(f"{API}/sendDocument", data=fields,
                   files={"document": (filename, data, "application/octet-stream")})
    except Exception as exc:  # noqa: BLE001
        print("[tg] sendDocument:", exc, flush=True)


def send_photo(chat_id: int, filename: str, data: bytes, caption: str = "") -> None:
    fields = {"chat_id": str(chat_id)}
    if caption:
        fields["caption"] = caption[:1000]
    try:
        with httpx.Client(timeout=120) as c:
            c.post(f"{API}/sendPhoto", data=fields, files={"photo": (filename, data)})
    except Exception as exc:  # noqa: BLE001
        print("[tg] sendPhoto:", exc, flush=True)


def download_telegram_file(file_id: str) -> bytes:
    g = tg("getFile", {"file_id": file_id})
    path = (g.get("result") or {}).get("file_path")
    if not path:
        raise RuntimeError("getFile sans file_path")
    with httpx.Client(timeout=180) as c:
        r = c.get(f"https://api.telegram.org/file/bot{TOKEN}/{path}")
        r.raise_for_status()
        return r.content


def gh_client() -> GithubActions:
    return GithubActions(
        os.environ.get("GITHUB_TOKEN", ""),
        os.environ.get("GITHUB_REPO", DEFAULT_REPO),
        os.environ.get("GITHUB_REF") or "main",
        os.environ.get("GITHUB_PREFIX", ""),
    )


def load_config(gh: GithubActions) -> dict:
    return gh.read_json_file(CONFIG_PATH) or {}


def save_config(gh: GithubActions, cfg: dict) -> None:
    gh.put_file(CONFIG_PATH, json.dumps(cfg, ensure_ascii=False, indent=2), "ci(bot): state")


def new_run_id() -> str:
    return "CRS_" + datetime.now(timezone.utc).strftime("%Y%m%d_%H%M")


def validate_spec(spec) -> tuple[bool, str, int, str]:
    images = spec if isinstance(spec, list) else (
        spec.get("images") if isinstance(spec, dict) else None)
    if not isinstance(images, list) or not images:
        return False, "aucune liste `images` trouvée", 0, ""
    bad = []
    names = set()
    for i, item in enumerate(images):
        if not isinstance(item, dict):
            bad.append(f"image {i} : pas un objet")
            continue
        name = str(item.get("name") or "").strip()
        url = str(item.get("url") or "").strip()
        if not name or not url.lower().startswith("http"):
            bad.append(f"image {i} : name ou url manquant")
        if name in names:
            bad.append(f"image {i} : nom dupliqué {name}")
        names.add(name)
    project = str(spec.get("project") or "assets") if isinstance(spec, dict) else "assets"
    if bad:
        return False, "; ".join(bad[:4]), len(images), project
    return True, "", len(images), project


def help_text() -> str:
    return (
        "*CRUSADER — commandes*\n"
        "/start · /aide · /statut\n"
        "/run F00 (colle un JSON ou envoie un .json)\n"
        "/run F01 · /run F03 [frames] · /run F04\n"
        "/f01 gha · /engine gha|gemini\n"
        "/gate · /oui · /non\n"
        "Envoie un audio pour remplacer `audio_clean.mp3`."
    )


def add_pending(cfg: dict, run_id: int, frigate: str, chat_id: int) -> None:
    cfg.setdefault("pending", []).append(
        {"run_id": run_id, "frigate": frigate, "chat_id": chat_id}
    )


def release_link(zf: zipfile.ZipFile) -> str:
    try:
        name = next(n for n in zf.namelist() if n.endswith("delivery.json"))
        d = json.loads(zf.read(name))
        return str(d.get("zip") or d.get("media") or "")
    except Exception:  # noqa: BLE001
        return ""


def deliver(gh: GithubActions, run_id: int, frigate: str, chat_id: int, st: dict) -> None:
    concl = st.get("conclusion")
    url = st.get("html_url", "")
    if concl != "success":
        send(chat_id, f"❌ *{frigate}* échec ({concl}).\n{url}")
        return

    arts = []
    for _ in range(20):
        arts = gh.list_artifacts(run_id)
        if arts:
            break
        time.sleep(3)
    if not arts:
        send(chat_id, f"⚠️ *{frigate}* OK mais aucun artifact.\n{url}")
        return

    pref = {"F00": "f00-assets", "F01": "f01b-output",
            "F03": "resultat-final", "F04": "clean-final"}.get(frigate, "")
    art = next((a for a in arts if pref and a.get("name", "").startswith(pref)), None)
    art = art or max(arts, key=lambda a: a.get("size_in_bytes", 0))
    raw = gh.download_artifact_zip(art["id"])
    if not raw:
        send(chat_id, f"⚠️ *{frigate}* : artifact illisible.\n{url}")
        return

    zf = zipfile.ZipFile(io.BytesIO(raw))
    link = release_link(zf)

    if frigate == "F00":
        rep = None
        try:
            name = next(n for n in zf.namelist() if n.endswith("report.json"))
            rep = json.loads(zf.read(name))
        except Exception:  # noqa: BLE001
            pass
        if rep:
            nb = (rep.get("downloaded") or 0) / max(rep.get("requested") or 1, 1)
            send(chat_id,
                 f"✅ *F00 ASSET* prêt — {rep.get('downloaded')}/{rep.get('requested')} images "
                 f"({nb:.0%}, {(rep.get('total_bytes') or 0) / 1e6:.1f} Mo)\n{url}")
            miss = rep.get("missing") or []
            if miss:
                lines = "".join(f"\n• {m.get('name')} — {m.get('reason')}" for m in miss[:25])
                send(chat_id, f"⚠️ Manquants ({len(miss)}) :{lines}")
        else:
            send(chat_id, f"✅ *F00 ASSET* prêt.\n{url}")

        imgs = [n for n in zf.namelist()
                if n.lower().endswith((".png", ".jpg", ".jpeg", ".webp"))]
        imgs.sort(key=lambda n: zf.getinfo(n).file_size, reverse=True)
        proofs = [n for n in imgs if zf.getinfo(n).file_size <= 9 * 1024 * 1024][:2] or imgs[:2]
        for n in proofs:
            data = zf.read(n)
            try:
                if len(data) <= 9 * 1024 * 1024:
                    send_photo(chat_id, os.path.basename(n), data,
                               caption=f"preuve — {os.path.basename(n)}")
                else:
                    send_doc(chat_id, os.path.basename(n), data,
                             caption=f"preuve — {os.path.basename(n)}")
            except Exception as exc:  # noqa: BLE001
                print("[deliver] preuve:", exc, flush=True)
        if link:
            send(chat_id, f"🔗 ZIP (GitHub Release) : {link}")
        else:
            send(chat_id, f"⚠️ Release indisponible — {url}")
        return

    msg = f"✅ *{frigate}* prêt"
    if link:
        msg += f"\n🔗 {link}"
    msg += f"\n{url}"
    send(chat_id, msg)

    if frigate == "F01":
        try:
            name = next(n for n in zf.namelist() if n.endswith("timing.json"))
            data = zf.read(name)
            send_doc(chat_id, "timing.json", data, caption="F01B — timing.json")
        except Exception:  # noqa: BLE001
            pass


def handle_run(text: str, chat_id: int, gh: GithubActions, cfg: dict) -> None:
    import master_commands as m

    key, inputs = m.parse_run(text)
    if not key:
        send(chat_id, "Usage : /run F00 | F01 | F03 [frames] | F04")
        return
    if m.needs_gate(key) and cfg.get("gate") != "valide":
        send(chat_id, "⛔ Gate non validé. Fais /gate puis /oui.")
        return
    running = gh.busy_frigate()
    if running:
        send(chat_id, f"⏳ {running} tourne déjà. Attends la fin (/statut).")
        return

    run_id = cfg.get("run_id") or new_run_id()
    mode = cfg.get("mode", "gamma")

    if key == "F00":
        idx = text.find("{")
        raw = text[idx:] if idx != -1 else cfg.get("f00_json", "")
        if not raw.strip():
            send(chat_id,
                 "🧱 *F00 ASSET* : colle le JSON après la commande ou envoie un fichier `.json`.")
            return
        try:
            spec = json.loads(raw)
        except Exception as exc:  # noqa: BLE001
            send(chat_id, f"❌ JSON invalide : {str(exc)[:200]}")
            return
        ok, err, nimg, project = validate_spec(spec)
        if not ok:
            send(chat_id, f"❌ JSON invalide : {err}")
            return
        if not gh.put_file("F00_ASSET_FORGE/IN/request.json",
                           json.dumps(spec, ensure_ascii=False, indent=2),
                           f"ci(F00): request {run_id}"):
            send(chat_id, "⚠️ Écriture de request.json impossible.")
            return
        rid = gh.dispatch("F00", {"run_id": run_id,
                                  "request_path": "F00_ASSET_FORGE/IN/request.json"})
        cfg.update(run_id=run_id, last="F00", gate="ouvert")
        add_pending(cfg, rid, "F00", chat_id)
        send(chat_id, f"🧱 *F00 ASSET* lancé — ~{nimg} images · run `{run_id}`\nRun : {rid}")
        return

    if key == "F01":
        audio = f"{mode}/F01_GRIMALDUS/F01A_CASTELLAN_AUDIO/OUT/audio_clean.mp3"
        if not gh.file_exists(audio):
            send(chat_id, f"⛔ `audio_clean.mp3` introuvable : `{audio}`\n→ Envoie l'audio d'abord.")
            return
        rid = gh.dispatch("F01", {"run_id": run_id, "mode": mode,
                                  "whisper_model": cfg.get("whisper_model", "medium")})
        cfg.update(run_id=run_id, last="F01", gate="ouvert")
        add_pending(cfg, rid, "F01", chat_id)
        send(chat_id, f"🔧 *F01B* (GitHub Actions) lancé · run `{run_id}`\nRun : {rid}")
        return

    if key == "F03":
        if cfg.get("engine") == "gemini":
            send(chat_id, "🎬 Moteur Gemini : rendu à faire dans l'ordinateur Gemini.")
            return
        total_frames = inputs.get("total_frames") or cfg.get("total_frames")
        if not total_frames:
            tj = gh.read_json_file(
                f"{mode}/F01_GRIMALDUS/F01B_GRIMALDUS/OUT/timing.json")
            if tj:
                total_frames = (tj.get("meta") or {}).get("total_frames")
        if not total_frames:
            send(chat_id, "⚠️ `total_frames` introuvable. Lance F01 ou force : `/run F03 8030`.")
            return
        rid = gh.dispatch("F03", {"run_id": run_id, "fps": "30",
                                  "composition": "CrusaderDelta",
                                  "total_frames": str(total_frames), "mode": mode})
        cfg.update(run_id=run_id, last="F03", gate="ouvert", total_frames=int(total_frames))
        add_pending(cfg, rid, "F03", chat_id)
        send(chat_id, f"🎬 *F03* lancé — {total_frames} frames · run `{run_id}`\nRun : {rid}")
        return

    if key == "F04":
        rid = gh.dispatch("F04", {"run_id": run_id, "mode": mode})
        cfg.update(run_id=run_id, last="F04", gate="valide")
        add_pending(cfg, rid, "F04", chat_id)
        send(chat_id, f"🎞️ *F04 + F05* lancés · run `{run_id}`\nRun : {rid}")


def handle(text: str, chat_id: int, gh: GithubActions, cfg: dict) -> None:
    cmd = (text or "").strip().split()
    cmd = cmd[0].split("@")[0].lower() if cmd else ""

    if cmd in ("/start", "/aide", "/help", ""):
        send(chat_id, help_text())
    elif cmd in ("/statut", "/status"):
        lines = ["*Statut CRUSADER*", f"Gate : {cfg.get('gate', 'ouvert')}",
                 f"Dernière frégate : {cfg.get('last', '—')}",
                 f"Dernier run_id : {cfg.get('run_id', '—')}", ""]
        try:
            lines.append(f"Occupé : {gh.busy_frigate() or 'non'}")
            for fr in ("F00", "F01", "F03", "F04"):
                st = gh.latest_for(fr)
                lines.append(f"{fr} : {human_status(st)}")
        except Exception as exc:  # noqa: BLE001
            lines.append(f"(GitHub indisponible : {str(exc)[:120]})")
        send(chat_id, "\n".join(lines))
    elif cmd == "/gate":
        last = cfg.get("last", "")
        if last == "F01":
            nxt = "F03"
            body = "Valide `timing.json` et les balises `miniature`."
        elif last == "F03":
            nxt = "F04"
            body = "Valide le rendu vidéo et la synchro."
        else:
            nxt = "la suite"
            body = "Rien à valider — lance d'abord /run F01."
        send(chat_id, f"*Gate humain*\n{body}\n\n/oui pour autoriser {nxt}, ou /non.")
    elif cmd == "/oui":
        cfg["gate"] = "valide"
        send(chat_id, "✅ Gate validé.")
    elif cmd == "/non":
        cfg["gate"] = "ouvert"
        send(chat_id, "❌ Gate rejeté.")
    elif cmd == "/engine":
        parts = text.split()
        choice = parts[1].lower() if len(parts) > 1 else ""
        if choice not in ("gha", "gemini"):
            send(chat_id, "Usage : /engine gha | /engine gemini")
        else:
            cfg["engine"] = choice
            send(chat_id, f"✅ Moteur F03 = *{choice}*.")
    elif cmd == "/f01":
        parts = text.split()
        choice = parts[1].lower() if len(parts) > 1 else ""
        if choice not in ("gha",):
            send(chat_id, "Modal n'est plus utilisé. Moteur F01 = gha.")
        else:
            cfg["f01_engine"] = "gha"
            send(chat_id, "✅ Moteur F01 = *gha*.")
    elif cmd in ("/deploy", "/token", "/modal-token"):
        send(chat_id, "Le bot tourne maintenant sur GitHub Actions — plus de déploiement Modal.")
    elif cmd == "/run":
        handle_run(text, chat_id, gh, cfg)
    else:
        send(chat_id, "Commande inconnue. Tape /aide.")


def process_update(update: dict, gh: GithubActions, cfg: dict) -> None:
    msg = update.get("message") or {}
    if not msg:
        return
    uid = int((msg.get("from") or {}).get("id", 0))
    if ALLOWED and str(uid) not in [x.strip() for x in ALLOWED.split(",") if x.strip()]:
        return
    chat = int((msg.get("chat") or {}).get("id", uid))
    text = msg.get("text", "") or ""

    doc = msg.get("document") or msg.get("audio") or msg.get("voice") or {}
    if doc:
        fname = str((msg.get("document") or {}).get("file_name", "")).lower()
        if fname.endswith(".json"):
            try:
                spec = json.loads(download_telegram_file(doc["file_id"]))
                ok, err, n, project = validate_spec(spec)
                if not ok:
                    send(chat, f"❌ JSON invalide : {err}\n"
                               "Attendu : {\"project\":\"...\", \"images\":[{\"name\":\"00_00_000\", \"url\":\"https://...\"}]}")
                else:
                    cfg["f00_json"] = json.dumps(spec, ensure_ascii=False)
                    send(chat, f"✅ JSON valide — projet « {project} », {n} images.\n"
                               "Tape /run F00 pour lancer le téléchargement.")
            except Exception as exc:  # noqa: BLE001
                send(chat, f"❌ JSON illisible : {str(exc)[:200]}")
        else:
            try:
                data = download_telegram_file(doc["file_id"])
                mode = cfg.get("mode", "gamma")
                path = f"{mode}/F01_GRIMALDUS/F01A_CASTELLAN_AUDIO/OUT/audio_clean.mp3"
                ok = gh.put_bytes(path, data, f"audio_clean.mp3 ({len(data) / 1e6:.1f} Mo)")
                send(chat, f"✅ Audio enregistré ({len(data) / 1e6:.1f} Mo) — {'OK' if ok else 'échec'}.")
            except Exception as exc:  # noqa: BLE001
                send(chat, f"❌ Audio erreur : {str(exc)[:200]}")
        return

    stripped = text.strip()
    if (stripped.startswith("{") or stripped.startswith("[")) and "http" in stripped:
        try:
            spec = json.loads(stripped)
            ok, err, n, project = validate_spec(spec)
            if not ok:
                send(chat, f"❌ JSON invalide : {err}")
            else:
                cfg["f00_json"] = json.dumps(spec, ensure_ascii=False)
                send(chat, f"✅ JSON valide — projet « {project} », {n} images.\n"
                           "Tape /run F00 pour lancer le téléchargement.")
        except Exception as exc:  # noqa: BLE001
            send(chat, f"❌ JSON illisible : {str(exc)[:200]}")
        return

    handle(text, chat, gh, cfg)


def main() -> None:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--update", default="")
    args = ap.parse_args()
    if not TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN absent")
    gh = gh_client()
    cfg = load_config(gh)

    if args.update:
        process_update(json.loads(args.update), gh, cfg)
        save_config(gh, cfg)
        print("[bot] update webhook traité", flush=True)
        return

    changed = False
    for item in list(cfg.get("pending", [])):
        st = gh.run_status(item["run_id"])
        if st.get("status") == "completed":
            try:
                deliver(gh, item["run_id"], item["frigate"], item["chat_id"], st)
            except Exception as exc:  # noqa: BLE001
                print("[deliver] erreur:", repr(exc), flush=True)
                send(item["chat_id"], f"❌ Livraison : {str(exc)[:200]}")
            cfg["pending"].remove(item)
            changed = True

    offset = int(cfg.get("offset") or 0)
    first = tg("getUpdates", {"offset": offset, "timeout": 5,
                              "allowed_updates": ["message"]}, timeout=15)
    if not first.get("ok"):
        print(f"[bot] getUpdates ignoré : {str(first.get('description'))[:90]}", flush=True)
    else:
        for _ in range(20):
            updates = (first if _ == 0 else tg(
                "getUpdates", {"offset": offset, "timeout": 5,
                               "allowed_updates": ["message"]}, timeout=15)).get("result") or []
            if not updates:
                break
            changed = True
            for update in updates:
                offset = max(offset, int(update.get("update_id", 0)) + 1)
                try:
                    process_update(update, gh, cfg)
                except Exception as exc:  # noqa: BLE001
                    print("[process]:", repr(exc), flush=True)
    cfg["offset"] = offset
    if changed:
        save_config(gh, cfg)
    print(f"[bot] offset={offset} pending={len(cfg.get('pending', []))}", flush=True)


if __name__ == "__main__":
    main()
