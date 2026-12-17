---
name: f00-master-of-watch
description: >-
  Frégate de contrôle de CRUSADER_DELTA_LIGHT. Bot Telegram en webhook (0 conteneur
  au repos) dont le SEUL rôle est de piloter deux frégates depuis le téléphone :
  F01_GRIMALDUS (Whisper → timing.json) et F03_SIGISMUND (rendu, moteur modal ou
  gemini). Gate humain obligatoire entre les deux. Token et secret Modal dédiés à
  ce projet, jamais partagés avec MURUS ou un autre projet.
---

# F00_MASTER_OF_WATCH — Le veilleur de CRUSADER

> Une seule frégate de contrôle par projet. Elle pilote les autres, **une par une**.
> Code Telegram/Modal/Actions copié du modèle MURUS ; seules les **commandes** et le
> **token** changent. **Jamais** partagé avec MURUS ou un autre projet
> (deux bots sur le même token = conflit HTTP 409).

## Rôle (unique)

Piloter, depuis Telegram, **exactement deux frégates** :

| Frégate | Rôle | Workflow déclenché |
|---|---|---|
| **F01_GRIMALDUS** | Whisper : audio → `timing.json` mot-à-mot (F01A audio = côté Gemini) | `f01b_grimaldus.yml` |
| **F03_SIGISMUND** | rendu : `roadmap+timing` → vidéo | `f03_render.yml` (si moteur `modal`) |
| **F04_HELBRECHT** | camouflage YouTube + **F05 LUTHER (strip)** → `clean_final.mp4` | `f04_helbrecht.yml` |

F04 et F05 sont **un seul workflow** : `f04_helbrecht.yml` contient le job `luther`
(`needs: helbrecht`), qui strip les métadonnées automatiquement après le camouflage.
F02 CASTELLAN n'est **pas** piloté ici (curation humaine hors bot).

## Architecture

```
Telegram (webhook)
   → POST /tg  (FastAPI sur Modal, répond 200 tout de suite)
   → process_update()  (fonction Modal, spawn)
   → master_commands.py (table + gate)
        ├── /run F01      → dispatch f01_grimaldus.yml  (Whisper)
        ├── /run F03      → dispatch f03_render.yml     (moteur modal)
        │                   OU guidage rendu Gemini      (moteur gemini)
        ├── /run F04      → dispatch f04_helbrecht.yml  (camouflage + F05 strip)
        ├── /gate /oui /non → gate humain (F01→F03, puis F03→F04)
        ├── /engine modal|gemini
        ├── /statut       → dernier run GitHub de F01, F03, F04
        └── /deploy       → f00_deploy.yml (redéploiement du bot)
```

Webhook = **0 conteneur au repos** (pas de polling, pas de watchdog). Cold start ~1–10 s.

## Le choix du moteur (F03)

`engine = modal | gemini` (mémorisé dans le Dict `crusader-config`, réglable par `/engine`).

- `modal` → dispatch GitHub Actions `f03_render.yml` (Docker Remotion, 10 workers).
  Nécessite `total_frames` (`/run F03 8030`).
- `gemini` → **aucun dispatch** : le rendu se fait dans l'ordinateur Gemini
  (séquences 1 min + assemblage FFmpeg). Le bot le rappelle à l'opérateur.

## Gate humain (obligatoire, ré-armé à chaque étage)

Le bot ne valide jamais à la place de l'opérateur. Le gate se **ré-arme** après chaque
frégate :

- **F01 → F03** : `/gate` → l'opérateur vérifie `timing.json` + balises `miniature` → `/oui`.
- **F03 → F04** : `/gate` → l'opérateur vérifie le rendu → `/oui`.

Tant que le gate n'est pas validé, `/run F03` (ou `/run F04`) est refusé.

## Règles

- **Un seul bot, un seul token, un seul secret Modal nommé** `crusader-telegram`.
- Secrets **jamais** dans le code (secret Modal + secrets GitHub Actions).
- Le bot n'exécute **jamais** deux frégates en même temps (`busy`).
- Le gate est **humain**.

## Fichiers

| Fichier | Rôle |
|---|---|
| `CODEBASE/modal_bot_web.py` | webhook FastAPI/Modal + `process_update` |
| `CODEBASE/master_commands.py` | table des commandes + logique de gate |
| `CODEBASE/github_actions.py` | dispatch + suivi des workflows (stdlib) |
| `CODEBASE/deploy_all.py` | déploie sur Modal + pose le webhook |
| `.github/workflows/f00_deploy.yml` | déploiement depuis GitHub Actions |
| `f00-master-of-watch-gemini/` | sous-frégate Gemini (skill + commandes) |
