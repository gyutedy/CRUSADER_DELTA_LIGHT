#!/usr/bin/env python3
"""deploy_all.py — déploie le bot CRUSADER (F00_MASTER_OF_WATCH) sur Modal.

Ordre :
    1. crée/maj le secret Modal `crusader-telegram` (si les valeurs sont en env)
    2. `modal deploy modal_bot_web.py`
    3. pose le webhook Telegram (register_webhook)

USAGE
    # local (lit ~/.modal.toml)
    python deploy_all.py

    # CI (GitHub Actions)
    MODAL_TOKEN_ID=ak-... MODAL_TOKEN_SECRET=as-... python deploy_all.py

ENV
    TELEGRAM_BOT_TOKEN, TELEGRAM_ALLOWED_USER_ID  (secret du bot)
    GITHUB_TOKEN                                  (PAT scope repo+workflow)
    GITHUB_REPO                                   (défaut: kioka8877-ux/CRUSADER)
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
os.environ.setdefault("PYTHONUTF8", "1")


def run(cmd):
    print(f"  $ {' '.join(cmd)}")
    r = subprocess.run(cmd, cwd=str(ROOT), env=os.environ, capture_output=True,
                       text=True, errors="replace")
    out = (r.stdout or "") + (r.stderr or "")
    if r.returncode != 0:
        print(out[-1800:])
        raise SystemExit(f"ECHEC : {cmd[-1]}")
    return out


def ensure_secret():
    tg = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    allowed = os.environ.get("TELEGRAM_ALLOWED_USER_ID", "").strip()
    if not tg or not allowed:
        print("[secret] TELEGRAM_BOT_TOKEN/ALLOWED absents -> on suppose "
              "'crusader-telegram' deja cree.")
        return
    kv = [f"TELEGRAM_BOT_TOKEN={tg}", f"TELEGRAM_ALLOWED_USER_ID={allowed}"]
    gh = os.environ.get("GITHUB_TOKEN", "").strip()
    # Ne PAS écraser un PAT durable par le token Actions éphémère (ghs_...).
    if gh and not gh.startswith("ghs_"):
        kv.append(f"GITHUB_TOKEN={gh}")
    kv.append(f"GITHUB_REPO={os.environ.get('GITHUB_REPO', 'kioka8877-ux/CRUSADER')}")
    ref = os.environ.get("GITHUB_REF", "").strip()
    if ref:
        kv.append(f"GITHUB_REF={ref}")
    print("[secret] creation/maj crusader-telegram")
    run([sys.executable, "-m", "modal", "secret", "create", "crusader-telegram",
         "--force", *kv])


def deploy_files():
    print("[deploy] modal deploy modal_files.py (app crusader-files)")
    out = run([sys.executable, "-m", "modal", "deploy", "modal_files.py"])
    print(out[-600:])


def deploy_transcribe():
    print("[deploy] modal deploy modal_transcribe.py (app crusader-transcribe)")
    out = run([sys.executable, "-m", "modal", "deploy", "modal_transcribe.py"])
    print(out[-600:])


def deploy():
    print("[deploy] modal deploy modal_bot_web.py")
    out = run([sys.executable, "-m", "modal", "deploy", "modal_bot_web.py"])
    print(out[-600:])


def set_webhook():
    print("[webhook] register_webhook")
    out = run([sys.executable, "-m", "modal", "run", "modal_bot_web.py::register_webhook"])
    print(out[-600:])


if __name__ == "__main__":
    ensure_secret()
    deploy_files()        # 0) serveur de fichiers (liens vidéo)
    deploy_transcribe()   # 1) l'app Whisper (appelée par le bot)
    deploy()              # 2) le bot webhook
    set_webhook()
    print("\n✅ Bot CRUSADER déployé. Envoie /start à ton bot Telegram.")
