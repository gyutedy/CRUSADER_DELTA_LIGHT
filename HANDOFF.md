# HANDOFF — CRUSADER bot Telegram + Modal (SANS secrets)

## Repo public
`github.com/gyutedy/CRUSADER_DELTA_LIGHT` — **tout est à la racine** (workflows dans `.github/workflows/`, code dans `all_drive_crusader/`, frégate bot dans `all_drive_crusader/F00_MASTER_OF_WATCH/`).

## Bot Telegram
- **@CrusaderWatchBot_bot** — verrouillé sur l'utilisateur (ALLOWED_USER_ID en secret Modal).
- Compte Modal : profil `l03428328`.
- Webhook : `https://l03428328--crusader-bot-webhook.us-east.modal.run/tg`

## Apps Modal déployées
| App | Fichier | Rôle |
|---|---|---|
| `crusader-bot` | `modal_bot_web.py` | bot webhook Telegram |
| `crusader-whisper` | `modal_transcribe.py` | Whisper (faster-whisper) → timing.json |
| `crusader-files` | `modal_files.py` | hébergement vidéos (liens) |

## Commandes du bot
`/start /aide` · `/run F01` · `/f01 modal|gha` · `/run F03 [frames]` · `/run F04`
`/engine modal|gemini` · `/gate /oui /non` · `/statut` · `/token ak-… as-…` · `/deploy`

## ✅ Ce qui marche (testé en réel)
- `/run F01` : lit `audio_clean.mp3` du repo → Whisper Modal → écrit `timing.json` dans le repo
  **et l'envoie en pièce jointe Telegram**. (commit `ci(F01B): timing via Modal CRS_…`)
- `crusader-files` : upload/download OK.
- `deliver_run` : après un run F03/F04, récupère l'artifact → héberge → **envoie le lien vidéo sur Telegram**.

## ⏳ En cours / à finir
1. **`docker-build`** (run GitHub `50056607688`) → publie `ghcr.io/gyutedy/crusader-remotion:latest`.
   Une fois l'image prête, `/run F03` peut rendre (sinon échec au `container:`).
   Suivi : https://github.com/gyutedy/CRUSADER_DELTA_LIGHT/actions
2. Après build : tester `/run F03` → recevoir le **lien vidéo** sur Telegram.
3. **F04** : camouflage + F05 strip → `clean_final.mp4` (lien Telegram).

## 🔴 Sécurité — À FAIRE
Révoquer/régénérer les tokens exposés dans le chat (Telegram BotFather `/revoke`, token Modal,
PAT GitHub). Remettre les nouveaux **uniquement** dans le secret Modal `crusader-telegram`
+ secrets GitHub Actions. Ne jamais coller un token en clair.

## Modèle Whisper
Actuellement `base` (rapide, mis pour les tests). Pour la qualité : remettre `medium`.

## Notes techniques
- Décode audio en WAV via ffmpeg → numpy (contourne un bug PyAV `metadata_errors`).
- Si un déploiement Modal semble « périmé » (ancien code servi), renommer l'app pour forcer du neuf.
- `latest_for` tolère les 404 (workflows absents).
