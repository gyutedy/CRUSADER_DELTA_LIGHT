#!/usr/bin/env python3
"""modal_bot_web.py — bot Telegram de CRUSADER (F00_MASTER_OF_WATCH).

Rôle UNIQUE : piloter les frégates depuis Telegram.
    F01_GRIMALDUS (Whisper)  -> déclenche .github/workflows/f01_grimaldus.yml
    F03_SIGISMUND (rendu)    -> déclenche .github/workflows/f03_render.yml (moteur modal)
                                ou guide le rendu dans l'ordinateur Gemini (moteur gemini)

ARCHITECTURE (webhook = 0 conteneur au repos)
    Telegram --POST /tg--> endpoint ASGI (répond 200 tout de suite)
                         +-- spawn process_update(update)  (fonction Modal)
                                 - vérifie l'utilisateur autorisé
                                 - exécute la commande (dispatch GitHub Actions)
                                 - répond sur Telegram

SECRET Modal `crusader-telegram`
    TELEGRAM_BOT_TOKEN, TELEGRAM_ALLOWED_USER_ID,
    GITHUB_TOKEN, GITHUB_REPO (défaut: kioka8877-ux/CRUSADER)

Dict Modal `crusader-config`
    tg_webhook_secret, gate (ouvert|valide), engine (modal|gemini),
    busy, run_id, mode (gamma|delta|alpha), total_frames

DÉPLOIEMENT
    python -m modal deploy modal_bot_web.py
    puis deploy_all.py pose le webhook Telegram automatiquement.
"""
import os

import modal

APP_NAME = "crusader-bot-v2"
HERE = os.path.dirname(os.path.abspath(__file__))

app = modal.App(APP_NAME)

image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install("fastapi[standard]", "httpx")
    .add_local_file(os.path.join(HERE, "github_actions.py"), "/root/github_actions.py", copy=True)
    .add_local_file(os.path.join(HERE, "master_commands.py"), "/root/master_commands.py", copy=True)
)

_secret = modal.Secret.from_name("crusader-telegram")
CONFIG = modal.Dict.from_name("crusader-config", create_if_missing=True)

DEFAULT_REPO = "kioka8877-ux/CRUSADER"


def _tg(method: str, params: dict) -> None:
    """Appel Telegram bas niveau."""
    import httpx

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    url = f"https://api.telegram.org/bot{token}/{method}"
    try:
        with httpx.Client(timeout=20) as c:
            c.post(url, json=params)
    except Exception as exc:  # noqa: BLE001
        print("[tg]", method, "erreur:", exc, flush=True)


def _send(chat_id: int, text: str) -> None:
    """Envoie un message. Essaie Markdown, replie en TEXTE BRUT si Telegram refuse
    (ex: underscore de audio_clean.mp3 qui casse le Markdown -> message perdu)."""
    import httpx

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    base = {"chat_id": chat_id, "text": text[:3900], "disable_web_page_preview": True}
    try:
        with httpx.Client(timeout=20) as c:
            r = c.post(url, json={**base, "parse_mode": "Markdown"})
            ok = False
            try:
                ok = bool(r.json().get("ok"))
            except Exception:  # noqa: BLE001
                ok = False
            if not ok:
                c.post(url, json=base)  # repli texte brut (toujours délivré)
    except Exception as exc:  # noqa: BLE001
        print("[tg] sendMessage erreur:", exc, flush=True)


def _send_doc(chat_id: int, filename: str, data: bytes, caption: str = "") -> None:
    """Envoie un fichier (output) sur Telegram dès qu'un livrable est prêt."""
    import httpx

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    url = f"https://api.telegram.org/bot{token}/sendDocument"
    fields = {"chat_id": str(chat_id)}
    if caption:
        fields["caption"] = caption[:1000]
    try:
        with httpx.Client(timeout=180) as c:
            c.post(url, data=fields, files={"document": (filename, data, "application/octet-stream")})
        print(f"[tg] sendDocument {filename} OK ({len(data)} o)", flush=True)
    except Exception as exc:  # noqa: BLE001
        print("[tg] sendDocument erreur:", exc, flush=True)


def _send_photo(chat_id: int, filename: str, data: bytes, caption: str = "") -> None:
    """Envoie une image en photo Telegram (preuve de succès F00)."""
    import httpx

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    url = f"https://api.telegram.org/bot{token}/sendPhoto"
    fields = {"chat_id": str(chat_id)}
    if caption:
        fields["caption"] = caption[:1000]
    try:
        with httpx.Client(timeout=120) as c:
            r = c.post(url, data=fields, files={"photo": (filename, data)})
            print(f"[tg] sendPhoto {filename} -> {r.status_code}", flush=True)
    except Exception as exc:  # noqa: BLE001
        print("[tg] sendPhoto erreur:", exc, flush=True)


def _engine() -> str:
    return CONFIG.get("engine", "modal")


def _f01_engine() -> str:
    """Moteur de F01 (Whisper) : 'gha' (GitHub Actions, défaut) ou 'modal'."""
    return CONFIG.get("f01_engine", "gha")


def _new_run_id() -> str:
    import datetime

    return "CRS_" + datetime.datetime.utcnow().strftime("%Y%m%d_%H%M")


def _gh():
    """Construit le client GitHub Actions depuis les secrets."""
    from github_actions import GithubActions

    token = os.environ.get("GITHUB_TOKEN", "")
    repo = os.environ.get("GITHUB_REPO", DEFAULT_REPO)
    # Branche utilisée pour lire le repo ET dispatcher (CRUSADER delta = delta-test3)
    ref = os.environ.get("GITHUB_REF") or CONFIG.get("ref") or "main"
    # Préfixe des fichiers si gamma/ n'est pas à la racine (ex: all_drive_crusader/)
    prefix = os.environ.get("GITHUB_PREFIX", "")
    return GithubActions(token, repo, ref, prefix)


def handle(text: str, chat_id: int) -> None:
    """Exécute une commande Telegram. Bloquant (appelé depuis process_update)."""
    import master_commands as m

    text = (text or "").strip()
    cmd = text.split()[0].lower() if text else ""

    # --- aide / start --------------------------------------------------------
    if cmd in ("/start", "/aide", "/help", ""):
        _send(chat_id, m.help_text())
        return

    # --- /statut -------------------------------------------------------------
    if cmd in ("/statut", "/status"):
        lines = ["*Statut CRUSADER*",
                 f"Gate : {CONFIG.get('gate', 'ouvert')}",
                 f"Moteur F01 : {_f01_engine()}",
                 f"Moteur F03 : {_engine()}",
                 f"Dernière frégate : {CONFIG.get('last', '—')}",
                 f"Dernier run_id : {CONFIG.get('run_id', '—')}", ""]
        try:
            from github_actions import human_status
            gh = _gh()
            running = gh.busy_frigate()
            lines.append(f"Occupé : {running or 'non'}")
            for fr in ("F00", "F01", "F03", "F04"):
                st = gh.latest_for(fr)
                lines.append(f"{fr} : {human_status(st)}")
                if st and st.get("html_url"):
                    lines.append(f"   {st['html_url']}")
        except Exception as exc:  # noqa: BLE001
            lines.append(f"(GitHub indisponible : {str(exc)[:120]})")
        _send(chat_id, "\n".join(lines))
        return

    # --- /engine modal|gemini ------------------------------------------------
    if cmd == "/engine":
        parts = text.split()
        choice = parts[1].lower() if len(parts) > 1 else ""
        if choice not in m.ENGINES:
            _send(chat_id, "Usage : /engine modal | /engine gemini")
            return
        CONFIG.put("engine", choice)
        _send(chat_id, f"✅ Moteur F03 = *{choice}*.")
        return

    # --- /token ak-.. as-.. : rotation du compte Modal ---------------------
    if cmd in ("/token", "/modal-token"):
        parts = text.split()
        ids = [p for p in parts[1:] if p.startswith("ak-")]
        secs = [p for p in parts[1:] if p.startswith("as-")]
        if not ids or not secs:
            _send(chat_id,
                  "Usage : /token ak-XXXX as-YYYY\n"
                  "(modal.com → Settings → API Tokens → Create token)\n"
                  "Ensuite /deploy pour redéployer la flotte sur ce compte.")
            return
        CONFIG.put("modal_token_id", ids[0])
        CONFIG.put("modal_token_secret", secs[0])
        _send(chat_id,
              f"✅ Token Modal enregistré (ID {ids[0][:10]}…).\n"
              "→ /deploy pour redéployer la flotte sur ce compte.")
        return

    # --- /f01 modal|gha : où tourne Whisper ---------------------------------
    if cmd == "/f01":
        parts = text.split()
        choice = parts[1].lower() if len(parts) > 1 else ""
        if choice not in ("modal", "gha"):
            _send(chat_id, "Usage : /f01 modal | /f01 gha")
            return
        CONFIG.put("f01_engine", choice)
        _send(chat_id, f"✅ Moteur F01 (Whisper) = *{choice}*.")
        return

    # --- /gate /oui /non -----------------------------------------------------
    if cmd == "/gate":
        last = CONFIG.get("last", "")
        if last == "F01":
            body = ("À valider avant F03 :\n"
                    "• `timing.json` mot-à-mot produit par F01\n"
                    "• les balises `miniature` sur la miniature")
            nxt = "F03"
        elif last == "F03":
            body = ("À valider avant F04 (finalisation) :\n"
                    "• le rendu vidéo (séquences + assemblage)\n"
                    "• la qualité et la synchro")
            nxt = "F04"
        else:
            body = "Rien à valider pour l'instant — lance d'abord /run F01."
            nxt = "la suite"
        _send(chat_id, f"*Gate humain*\n{body}\n\nRéponds /oui pour autoriser {nxt}, ou /non.")
        return
    if cmd == "/oui":
        CONFIG.put("gate", "valide")
        _send(chat_id, "✅ Gate validé. Tu peux lancer la frégate suivante.")
        return
    if cmd == "/non":
        CONFIG.put("gate", "ouvert")
        _send(chat_id, "❌ Gate rejeté.")
        return

    # --- /run F0X ------------------------------------------------------------
    if cmd == "/run":
        key, inputs = m.parse_run(text)
        if not key:
            _send(chat_id, "Usage : /run F01 | /run F03 [frames]")
            return

        if m.needs_gate(key) and CONFIG.get("gate") != "valide":
            _send(chat_id, "⛔ Gate non validé. Fais /gate puis /oui avant cette frégate.")
            return

        # Génère / mémorise l'identité du run
        run_id = CONFIG.get("run_id") or _new_run_id()
        mode = CONFIG.get("mode", "gamma")

        try:
            gh = _gh()

            # Verrou = statut GitHub RÉEL (se lève tout seul à la fin du run)
            running = gh.busy_frigate()
            if running:
                _send(chat_id, f"⏳ {running} tourne déjà. Attends la fin (/statut).")
                return

            if key == "F00":
                # JSON Gemini : soit inline après /run F00 {...}, soit uploadé avant
                import json as _json

                idx = text.find("{")
                raw = text[idx:] if idx != -1 else (CONFIG.get("f00_json") or "")
                if not raw.strip():
                    _send(chat_id,
                          "🧱 *F00 ASSET* : il me faut le JSON de Gemini.\n"
                          "→ Dépose un fichier `.json` (trombone), ou colle-le après la commande :\n"
                          "`/run F00 {\"project\":\"...\",\"images\":[{\"name\":\"00_00_270\",\"url\":\"...\"}]}`")
                    return
                try:
                    spec = _json.loads(raw)
                except Exception as exc:  # noqa: BLE001
                    _send(chat_id, f"❌ JSON invalide : {str(exc)[:200]}")
                    return
                nimg = len(spec) if isinstance(spec, list) else (
                    sum(len(v) for v in spec.values() if isinstance(v, list))
                    if isinstance(spec, dict) else 0)
                if not nimg:
                    _send(chat_id, "❌ JSON incompréhensible (aucune liste d'images détectée).")
                    return
                wrote = gh.put_file(
                    "F00_ASSET_FORGE/IN/request.json",
                    _json.dumps(spec, ensure_ascii=False, indent=2),
                    f"ci(F00): request {run_id}",
                )
                if not wrote:
                    _send(chat_id, "⚠️ Impossible d'écrire `request.json` dans le repo.")
                    return
                rid = gh.dispatch("F00", {
                    "run_id": run_id,
                    "request_path": "F00_ASSET_FORGE/IN/request.json",
                })
                CONFIG.put("run_id", run_id)
                CONFIG.put("last", "F00")
                CONFIG.put("gate", "ouvert")
                proj = (spec.get("project") if isinstance(spec, dict) else None) or "assets"
                _send(chat_id,
                      f"🧱 *F00 ASSET* lancé — projet « {proj} » · ~{nimg} images.\n"
                      f"run_id : `{run_id}` · Run GitHub : {rid}\n"
                      f"→ téléchargement → format détecté → zip.\n"
                      f"Je t'envoie le *ZIP + 2 photos preuve + rapport* ici dès que c'est prêt.")
                deliver_run.spawn(rid, "F00", chat_id)
                return

            if key == "F01":
                # GARDE : F01B a besoin de l'audio_clean.mp3 validé par F01A
                audio_path = f"{mode}/F01_GRIMALDUS/F01A_CASTELLAN_AUDIO/OUT/audio_clean.mp3"
                if not gh.file_exists(audio_path):
                    _send(chat_id,
                          "⛔ `audio_clean.mp3` introuvable :\n"
                          f"`{audio_path}`\n\n"
                          "→ Termine **F01A** d'abord (voix + validation des silences), "
                          "puis dépose l'audio validé. F01B ne peut pas transcrire sans lui.")
                    return
                whisper_model = CONFIG.get("whisper_model", "medium")

                if _f01_engine() == "gha":
                    # Variante GitHub Actions (commit timing.json via le workflow)
                    rid = gh.dispatch("F01", {
                        "run_id": run_id,
                        "mode": mode,
                        "whisper_model": whisper_model,
                    })
                    CONFIG.put("run_id", run_id)
                    CONFIG.put("last", "F01")
                    CONFIG.put("gate", "ouvert")
                    _send(chat_id,
                          f"🔧 *F01B (matrice GitHub Actions)* lancé (Whisper {whisper_model}).\n"
                          f"run_id : `{run_id}`\nRun GitHub : {rid}\n"
                          f"→ split → chunks parallèles → concat.\n"
                          f"Je t'enverrai *timing.json* ici dès que c'est prêt.")
                    deliver_run.spawn(rid, "F01", chat_id)
                    return

                # Variante MODAL : Whisper dans l'app crusader-whisper
                import base64 as _b64
                print("[F01] read audio...", flush=True)
                raw = gh.read_file_bytes(audio_path)
                if not raw:
                    _send(chat_id, "⛔ Impossible de lire audio_clean.mp3 depuis le repo.")
                    return
                print(f"[F01] audio lu {len(raw)} octets — send msg", flush=True)
                _send(chat_id, "🧠 Whisper sur Modal… (1–2 min)")
                from modal import Function
                fn = Function.from_name("crusader-whisper", "transcribe_upload")
                print("[F01] remote() lance...", flush=True)
                res = fn.remote(
                    _b64.b64encode(raw).decode("ascii"),
                    filename="audio_clean.mp3", model=whisper_model, fps=30,
                )
                print(f"[F01] remote() fini ok={res.get('ok')}", flush=True)
                if not res.get("ok"):
                    _send(chat_id, f"❌ Whisper échec : {res.get('error', '?')}")
                    return
                import json as _json
                timing = res["timing"]
                txt = _json.dumps(timing, ensure_ascii=False, indent=2)
                out_path = f"{mode}/F01_GRIMALDUS/F01B_GRIMALDUS/OUT/timing.json"
                wrote = gh.put_file(out_path, txt, f"ci(F01B): timing via Modal {run_id}")
                print(f"[F01] put_file wrote={wrote}", flush=True)
                m = timing.get("meta", {})
                CONFIG.put("run_id", run_id)
                CONFIG.put("last", "F01")
                CONFIG.put("gate", "ouvert")
                CONFIG.put("total_frames", m.get("total_frames"))
                _send(chat_id,
                      f"✅ *F01B* (Whisper Modal) terminé.\n"
                      f"mots : {m.get('word_count')} · frames : {m.get('total_frames')} · langue : {m.get('language')}\n"
                      f"timing.json {'→ écrit dans le repo' if wrote else '⚠️ NON écrit (commit échoué)'}.\n"
                      f"→ /gate puis /run F03.")
                # COPIE de l'output sur Telegram
                _send_doc(chat_id, f"timing_{run_id}.json", txt.encode("utf-8"),
                          caption=f"F01B timing.json — {m.get('word_count')} mots · {m.get('total_frames')} frames · {m.get('language')}")

            elif key == "F03":
                engine = _engine()

                if engine == "gemini":
                    _send(chat_id,
                          "🎬 Moteur *Gemini* : le rendu se fait dans l'ordinateur Gemini "
                          "(séquences 1 min + assemblage FFmpeg). Aucun dispatch GitHub.")
                    return

                # total_frames : la VÉRITÉ est timing.meta.total_frames (même audio)
                total_frames = inputs.get("total_frames") or CONFIG.get("total_frames")
                auto = False
                if not total_frames:
                    tj = gh.read_json_file(
                        f"{mode}/F01_GRIMALDUS/F01B_GRIMALDUS/OUT/timing.json")
                    if tj:
                        total_frames = (tj.get("meta") or {}).get("total_frames")
                        auto = total_frames is not None

                if not total_frames:
                    _send(chat_id,
                          "⚠️ `total_frames` introuvable (timing.json absent ou vide).\n"
                          "Lance F01 d'abord, ou force : `/run F03 8030`.")
                    return

                rid = gh.dispatch("F03", {
                    "run_id": run_id,
                    "fps": "30",
                    "composition": "CrusaderDelta",
                    "total_frames": str(total_frames),
                    "mode": mode,
                })
                CONFIG.put("run_id", run_id)
                CONFIG.put("last", "F03")
                CONFIG.put("total_frames", int(total_frames))
                CONFIG.put("gate", "ouvert")   # le rendu devra être validé avant F04
                src = " (lu depuis timing.json)" if auto else ""
                _send(chat_id,
                      f"🎬 *F03 SIGISMUND* lancé (moteur modal).\n"
                      f"run_id : `{run_id}` · frames : {total_frames}{src}\n"
                      f"Run GitHub : {rid}\n→ /statut pour suivre, puis /gate.\n"
                      f"Je t'enverrai le *lien vidéo* ici dès que c'est prêt.")
                deliver_run.spawn(rid, "F03", chat_id)

            elif key == "F04":
                rid = gh.dispatch("F04", {"run_id": run_id, "mode": mode})
                CONFIG.put("run_id", run_id)
                CONFIG.put("last", "F04")
                CONFIG.put("gate", "valide")   # dernier étage : F04+F05 enchaînés
                _send(chat_id,
                      f"🎞️ *F04 HELBRECHT* lancé (camouflage YouTube).\n"
                      f"F05 LUTHER (strip métadonnées) s'exécute automatiquement après.\n"
                      f"run_id : `{run_id}` · Run GitHub : {rid}\n→ /statut pour suivre.\n"
                      f"Je t'enverrai le *clean_final.mp4* (lien) ici dès que c'est prêt.")
                deliver_run.spawn(rid, "F04", chat_id)

        except Exception as exc:  # noqa: BLE001
            _send(chat_id, f"❌ Erreur dispatch : {str(exc)[:300]}")
        return

    # --- /deploy (rotation compte Modal incluse) -----------------------------
    if cmd == "/deploy":
        try:
            gh = _gh()
            inputs = {"note": "deploy via telegram"}
            tid = CONFIG.get("modal_token_id")
            tsec = CONFIG.get("modal_token_secret")
            if tid:
                inputs["modal_token_id"] = tid
            if tsec:
                inputs["modal_token_secret"] = tsec
            pat = os.environ.get("GITHUB_TOKEN", "")
            if pat and not pat.startswith("ghs_"):
                inputs["github_token"] = pat
            rid = gh.dispatch("DEPLOY", inputs)
            acct = f" (compte Modal {tid[:10]}…)" if tid else " (secrets du repo)"
            _send(chat_id, f"🚀 Redéploiement lancé{acct}.\nRun GitHub : {rid}")
        except Exception as exc:  # noqa: BLE001
            _send(chat_id, f"❌ Erreur déploiement : {str(exc)[:300]}")
        return

    _send(chat_id, "Commande inconnue. Tape /aide.")


def handle_audio(chat_id: int, msg: dict) -> None:
    """Reçoit un fichier audio envoyé sur Telegram et l'écrit comme audio_clean.mp3 du repo."""
    import httpx

    try:
        doc = msg.get("document") or msg.get("audio") or msg.get("voice") or {}
        fid = doc.get("file_id")
        print(f"[audio] file_id ok={bool(fid)} size={doc.get('file_size')} name={doc.get('file_name')}", flush=True)
        _send(chat_id, "📥 Audio reçu, je l'enregistre comme audio_clean.mp3 du repo…")
        if not fid:
            _send(chat_id, "Envoie l'audio en *fichier/document* (trombone) pour remplacer audio_clean.mp3.")
            return
        token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
        with httpx.Client(timeout=180) as c:
            g = c.get(f"https://api.telegram.org/bot{token}/getFile", params={"file_id": fid}).json()
            print("[audio] getFile ok=", g.get("ok"), "desc=", g.get("description"), flush=True)
            fp = g["result"]["file_path"]
            r = c.get(f"https://api.telegram.org/file/bot{token}/{fp}")
            data = r.content
        print("[audio] téléchargé", len(data), "octets", flush=True)
        mode = CONFIG.get("mode", "gamma")
        path = f"{mode}/F01_GRIMALDUS/F01A_CASTELLAN_AUDIO/OUT/audio_clean.mp3"
        ok = _gh().put_bytes(path, data, f"audio_clean.mp3 (upload Telegram {len(data)/1e6:.1f} Mo)")
        print("[audio] put_bytes", ok, flush=True)
        _send(chat_id,
              f"✅ Audio enregistré ({len(data) / 1e6:.1f} Mo) → `audio_clean.mp3` "
              f"{'mis à jour (c\'est désormais l\'audio utilisé)' if ok else '⚠️ écriture ÉCHOUÉE'}.\n"
              f"→ Tape `/run F01` pour transcrire.")
    except Exception as exc:  # noqa: BLE001
        print("[audio] EXCEPTION:", repr(exc), flush=True)
        try:
            _send(chat_id, f"❌ Audio erreur : {str(exc)[:300]}")
        except Exception:  # noqa: BLE001
            pass


def handle_f00_text(chat_id: int, raw: str) -> None:
    """Reçoit le JSON F00 collé en TEXTE (fallback sans téléchargement)."""
    import json as _json

    try:
        spec = _json.loads(raw)
    except Exception as exc:  # noqa: BLE001
        _send(chat_id, f"❌ JSON invalide : {str(exc)[:200]}")
        return
    nimg = len(spec) if isinstance(spec, list) else (
        sum(len(v) for v in spec.values() if isinstance(v, list))
        if isinstance(spec, dict) else 0)
    if not nimg:
        _send(chat_id, "❌ JSON incompréhensible (aucune liste d'images détectée).")
        return
    CONFIG.put("f00_json", _json.dumps(spec, ensure_ascii=False))
    proj = (spec.get("project") if isinstance(spec, dict) else None) or "assets"
    _send(chat_id,
          f"✅ JSON valide — projet « {proj} » · ~{nimg} images.\n"
          f"→ Tape `/run F00 asset` pour lancer le téléchargement.")


def handle_f00_json(chat_id: int, msg: dict) -> None:
    """Reçoit un fichier .json (Gemini) sur Telegram : le valide et le mémorise
    pour que `/run F00` puisse le lancer."""
    import json as _json

    import httpx

    try:
        doc = msg.get("document") or {}
        fid = doc.get("file_id")
        print(f"[f00json] file_id ok={bool(fid)} name={doc.get('file_name')}", flush=True)
        if not fid:
            _send(chat_id, "Envoie le JSON en fichier/document (.json).")
            return
        _send(chat_id, "📥 JSON reçu, je le valide…")
        import time as _t

        token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
        data = None
        last = None
        for attempt in range(4):
            try:
                with httpx.Client(timeout=60) as c:
                    g = c.get(
                        f"https://api.telegram.org/bot{token}/getFile",
                        params={"file_id": fid},
                    ).json()
                if not g.get("ok"):
                    last = g.get("description", "getFile KO")
                    _t.sleep(3)
                    continue
                fp = g["result"]["file_path"]
                # client NEUF (évite une connexion keep-alive déjà fermée par Telegram)
                with httpx.Client(timeout=180) as c2:
                    r = c2.get(f"https://api.telegram.org/file/bot{token}/{fp}")
                    r.raise_for_status()
                    data = r.content
                if data:
                    break
            except Exception as exc:  # noqa: BLE001
                last = exc
                print(f"[f00json] download essai {attempt + 1} échoué: {exc!r}", flush=True)
                _t.sleep(3)
        if not data:
            _send(chat_id,
                  f"❌ Impossible de récupérer le fichier depuis Telegram après 4 essais ({str(last)[:160]}).\n"
                  "→ Renvoie le `.json` (ou colle son contenu ici après `/run F00`).")
            return
        try:
            spec = _json.loads(data.decode("utf-8", "replace"))
        except Exception as exc:  # noqa: BLE001
            _send(chat_id, f"❌ JSON invalide : {str(exc)[:200]}")
            return
        nimg = len(spec) if isinstance(spec, list) else (
            sum(len(v) for v in spec.values() if isinstance(v, list))
            if isinstance(spec, dict) else 0)
        if not nimg:
            _send(chat_id, "❌ JSON incompréhensible (aucune liste d'images détectée).")
            return
        CONFIG.put("f00_json", _json.dumps(spec, ensure_ascii=False))
        proj = (spec.get("project") if isinstance(spec, dict) else None) or "assets"
        _send(chat_id,
              f"✅ JSON valide — projet « {proj} » · ~{nimg} images.\n"
              f"→ Tape `/run F00 asset` pour lancer le téléchargement.")
    except Exception as exc:  # noqa: BLE001
        print("[f00json] EXCEPTION:", repr(exc), flush=True)
        try:
            _send(chat_id, f"❌ JSON F00 erreur : {str(exc)[:300]}")
        except Exception:  # noqa: BLE001
            pass


# ── Livraison d'un artifact F03/F04 (veille en fond, héberge + lien Telegram) ──
@app.function(image=image, secrets=[_secret], timeout=10800)
def deliver_run(gh_run_id: int, frigate: str, chat_id: int) -> None:
    """Attend la fin d'un run GitHub Actions, récupère l'artifact, lit son
    delivery.json (GitHub Release) et envoie le LIEN direct sur Telegram."""
    import io
    import json
    import time
    import zipfile

    import httpx

    from github_actions import GithubActions

    gh = GithubActions(os.environ.get("GITHUB_TOKEN", ""),
                       os.environ.get("GITHUB_REPO", DEFAULT_REPO),
                       os.environ.get("GITHUB_REF", "main"))
    _send(chat_id, f"👀 {frigate} : je surveille le rendu, je te préviens dës qu'il est prêt.")

    st = None
    for _ in range(2500):  # ~ jusqu'à 2 h (poll 3 s)
        st = gh.run_status(gh_run_id)
        if st.get("status") == "completed":
            break
        time.sleep(3)

    concl = (st or {}).get("conclusion")
    url = (st or {}).get("html_url", "")
    if concl != "success":
        _send(chat_id, f"❌ *{frigate}* echec ({concl}).\n{url}")
        return

    # Les artifacts ne sont publiés que quelques secondes APRÈS la fin du run :
    # on patiente et on réessaie (sinon "aucun artifact").
    arts = []
    for _w in range(40):
        arts = gh.list_artifacts(gh_run_id)
        if arts:
            break
        time.sleep(3)
    print(f"[deliver] {frigate} artifacts=", [a.get('name') for a in arts], flush=True)
    if not arts:
        _send(chat_id, f"⚠️ *{frigate}* OK mais aucun artifact après attente (vérifie la page du run : {url}).")
        return
    pref = {"F01": "timing-json", "F03": "resultat-final", "F04": "clean-final"}.get(frigate.upper())
    art = next((a for a in arts if a.get("name") == pref), None) or \
        max(arts, key=lambda a: a.get("size_in_bytes", 0))
    raw = None
    for _w in range(5):
        raw = gh.download_artifact_zip(art["id"])
        if raw:
            break
        time.sleep(3)
    print(f"[deliver] download artifact '{art.get('name')}' -> {len(raw) if raw else 0} o", flush=True)
    if not raw:
        _send(chat_id, f"⚠️ *{frigate}* : artifact illisible.")
        return

    zf = zipfile.ZipFile(io.BytesIO(raw))

    # ── F00 : zip + 2 photos preuve + rapport ──
    if frigate.upper() == "F00":
        names = zf.namelist()
        rep = None
        try:
            rj = next(n for n in names if n.endswith("report.json"))
            rep = json.loads(zf.read(rj))
        except Exception:  # noqa: BLE001
            rep = None
        if rep:
            _send(chat_id,
                  f"✅ *F00 ASSET* prêt — {rep.get('downloaded')}/{rep.get('requested')} images "
                  f"({(rep.get('total_bytes') or 0) / 1e6:.1f} Mo)\n{url}")
            miss = rep.get("missing") or []
            if miss:
                lines = "".join(f"\n• {m.get('name')} — {m.get('reason')}" for m in miss[:25])
                _send(chat_id, f"⚠️ Manquants ({len(miss)}) :{lines}")
            else:
                _send(chat_id, "🎯 Aucun lien mort — tout est téléchargé.")
        else:
            _send(chat_id, f"✅ *F00 ASSET* prêt.\n{url}")

        imgs = [n for n in names if n.lower().endswith((".png", ".jpg", ".jpeg", ".webp"))]
        imgs.sort(key=lambda n: zf.getinfo(n).file_size, reverse=True)
        proofs = [n for n in imgs if zf.getinfo(n).file_size <= 9 * 1024 * 1024][:2] or imgs[:2]
        for n in proofs:
            data = zf.read(n)
            try:
                if len(data) <= 9 * 1024 * 1024:
                    _send_photo(chat_id, os.path.basename(n), data,
                                caption=f"preuve — {os.path.basename(n)}")
                else:
                    _send_doc(chat_id, os.path.basename(n), data,
                              caption=f"preuve — {os.path.basename(n)}")
            except Exception as exc:  # noqa: BLE001
                print(f"[deliver] preuve {n} ignoree: {exc!r}", flush=True)

        inner = next((n for n in names if n.lower().endswith(".zip")), None)
        if inner:
            zdata = zf.read(inner)
            zname = os.path.basename(inner)

            # Lien de téléchargement = GitHub Release (aucun Modal, aucun crédit)
            delivery = None
            try:
                dj = next(n for n in names if n.endswith("delivery.json"))
                delivery = json.loads(zf.read(dj))
            except Exception:  # noqa: BLE001
                delivery = None
            if not delivery:
                delivery = gh.read_json_file("all_drive_crusader/F00_ASSET_FORGE/OUT/delivery.json")
            link = ""
            if delivery and delivery.get("zip"):
                link = str(delivery["zip"])
                try:
                    with httpx.Client(timeout=60, follow_redirects=True) as c:
                        h = c.head(link)
                        print(f"[deliver] release HEAD {h.status_code}", flush=True)
                        if h.status_code in (403, 404):
                            link = ""
                except Exception as exc:  # noqa: BLE001
                    print("[deliver] verification lien:", repr(exc), flush=True)

            if len(zdata) <= 45 * 1024 * 1024:
                _send_doc(chat_id, zname, zdata, caption=f"F00 — {zname} ({len(zdata) / 1e6:.1f} Mo)")
            if link:
                msg = f"🔗 ZIP (GitHub Release) : {link}"
                if delivery and delivery.get("report"):
                    msg += f"\n📄 Rapport : {delivery['report']}"
                _send(chat_id, msg)
            else:
                _send(chat_id, "⚠️ Release indisponible — envoi des images en archives morcelées.")
                try:
                    inner_zf = zipfile.ZipFile(io.BytesIO(zdata))
                    entries = [n for n in inner_zf.namelist() if not n.endswith("/")]
                    groups, cur, size = [], [], 0
                    for n in entries:
                        sz = inner_zf.getinfo(n).file_size
                        if cur and size + sz > 40 * 1024 * 1024:
                            groups.append(cur)
                            cur, size = [], 0
                        cur.append(n)
                        size += sz
                    if cur:
                        groups.append(cur)
                    for i, grp in enumerate(groups, 1):
                        buf = io.BytesIO()
                        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as out:
                            for n in grp:
                                out.writestr(n, inner_zf.read(n))
                        part = f"{os.path.splitext(zname)[0]}_part{i:02d}.zip"
                        _send_doc(chat_id, part, buf.getvalue(), caption=f"F00 — {part}")
                except Exception as exc:  # noqa: BLE001
                    print("[deliver] morcelage zip erreur:", exc, flush=True)
        return

    media = [n for n in zf.namelist() if n.lower().endswith((".mp4", ".mov", ".json"))]
    if not media:
        _send(chat_id, f"⚠️ *{frigate}* : pas de média dans l'artifact '{art['name']}'.")
        return
    media.sort(key=lambda n: zf.getinfo(n).file_size, reverse=True)
    name = os.path.basename(media[0])
    data = zf.read(media[0])
    mb = len(data) / 1e6

    # Lien = GitHub Release (aucun Modal, aucun crédit)
    link = ""
    try:
        dj = next(n for n in zf.namelist() if n.endswith("delivery.json"))
        delivery = json.loads(zf.read(dj))
        link = str(delivery.get("media") or delivery.get("zip") or "")
    except Exception:  # noqa: BLE001
        pass
    if link:
        try:
            with httpx.Client(timeout=60, follow_redirects=True) as c:
                h = c.head(link)
                print(f"[deliver] release HEAD {h.status_code}", flush=True)
                if h.status_code in (403, 404):
                    link = ""
        except Exception as exc:  # noqa: BLE001
            print("[deliver] verification lien:", repr(exc), flush=True)

    msg = f"✅ *{frigate}* prêt — {name} ({mb:.1f} Mo)"
    if link:
        msg += f"\n🔗 {link}"
    msg += f"\n{url}"
    _send(chat_id, msg)

    # Fichiers légers (json) -> aussi en pièce jointe directe
    if len(data) <= 45 * 1024 * 1024 and name.lower().endswith(".json"):
        _send_doc(chat_id, name, data, caption=f"{frigate} — {name}")


# ── Fonction de traitement (spawned par le webhook) ──────────────────────────
@app.function(image=image, secrets=[_secret], timeout=600)
def process_update(update: dict) -> None:
    allowed = os.environ.get("TELEGRAM_ALLOWED_USER_ID", "").strip()
    msg = update.get("message") or {}
    if not msg:
        return
    user = msg.get("from") or {}
    uid = int(user.get("id", 0))
    chat = int((msg.get("chat") or {}).get("id", uid))
    text = msg.get("text", "") or ""
    print(f"[process] uid={uid} text={text!r}", flush=True)

    if allowed:
        ok = str(uid) in [x.strip() for x in allowed.split(",") if x.strip()]
        if not ok:
            print("[process] utilisateur non autorisé", uid, flush=True)
            return

    # Fichier envoyé : .json -> requête F00 ASSET ; audio -> audio_clean.mp3
    if msg.get("document") or msg.get("audio") or msg.get("voice"):
        print("[process] fichier media recu — keys:", list(msg.keys()), flush=True)
        fname = ((msg.get("document") or {}).get("file_name") or "").lower()
        if fname.endswith(".json"):
            try:
                handle_f00_json(chat, msg)
            except Exception as exc:  # noqa: BLE001
                print("[process] handle_f00_json erreur:", exc, flush=True)
            return
        try:
            handle_audio(chat, msg)
        except Exception as exc:  # noqa: BLE001
            print("[process] handle_audio erreur:", exc, flush=True)
        return

    # JSON collé en texte (commence par { ou [ et contient une URL) -> requête F00
    st = text.strip()
    if (st.startswith("{") or st.startswith("[")) and "http" in st:
        try:
            handle_f00_text(chat, st)
        except Exception as exc:  # noqa: BLE001
            print("[process] handle_f00_text erreur:", exc, flush=True)
        return

    try:
        handle(text, chat)
    except Exception as exc:  # noqa: BLE001
        print("[process] handle erreur:", exc, flush=True)
        try:
            _send(chat, "Erreur interne : " + str(exc)[:300])
        except Exception:  # noqa: BLE001
            pass


# ── Endpoint webhook (ASGI) ──────────────────────────────────────────────────
@app.function(image=image, secrets=[_secret], timeout=120)
@modal.asgi_app()
def webhook():
    from fastapi import FastAPI, Request
    from fastapi.responses import JSONResponse

    web = FastAPI()

    @web.get("/")
    def root():
        return {"ok": True, "service": APP_NAME}

    @web.post("/tg")
    async def tg(request: Request):
        try:
            expected = await CONFIG.get.aio("tg_webhook_secret", "")
        except Exception:  # noqa: BLE001
            expected = os.environ.get("TELEGRAM_WEBHOOK_SECRET", "")
        if expected and request.headers.get("x-telegram-bot-api-secret-token", "") != expected:
            return JSONResponse({"ok": False, "error": "bad secret"}, status_code=403)
        try:
            update = await request.json()
        except Exception:  # noqa: BLE001
            return JSONResponse({"ok": False, "error": "bad json"}, status_code=400)
        print("[webhook] update", update.get("update_id"), "spawn...", flush=True)
        await process_update.spawn.aio(update)
        return {"ok": True}

    return web


# ── Outils de déploiement ────────────────────────────────────────────────────
@app.function(image=image, secrets=[_secret], timeout=120)
def register_webhook(web_url: str = "") -> dict:
    """Pose le webhook Telegram depuis Modal (le token y est déjà)."""
    import json
    import secrets
    import urllib.parse
    import urllib.request

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        return {"ok": False, "error": "TELEGRAM_BOT_TOKEN absent du secret"}
    wh_secret = CONFIG.get("tg_webhook_secret") or secrets.token_urlsafe(24)
    CONFIG.put("tg_webhook_secret", wh_secret)
    if not web_url:
        web_url = webhook.get_web_url()
    hook = web_url.rstrip("/") + "/tg"
    q = urllib.parse.urlencode({"url": hook, "secret_token": wh_secret})
    try:
        with urllib.request.urlopen(
            f"https://api.telegram.org/bot{token}/setWebhook?{q}", timeout=30
        ) as r:
            data = json.load(r)
        return {"ok": bool(data.get("ok")), "url": hook, "desc": data.get("description", "")}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)[:300]}


@app.function(image=image, secrets=[_secret], timeout=60)
def webhook_info() -> dict:
    """État du webhook Telegram (debug)."""
    import json
    import urllib.request

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        return {"ok": False}
    try:
        with urllib.request.urlopen(
            f"https://api.telegram.org/bot{token}/getWebhookInfo", timeout=20
        ) as r:
            return json.load(r)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)[:300]}

# build-marker: 1797519821

# build-marker: 1797520189

# marker 1797520960

# marker 1797521368

# m 1797524231

# m 1797525141

# m 1797525261

# m 1797590534

# m 1797591288

# m 1797676266
