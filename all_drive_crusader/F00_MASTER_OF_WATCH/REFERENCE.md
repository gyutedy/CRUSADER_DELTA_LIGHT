# F00_MASTER_OF_WATCH — REFERENCE (DEV)

## Architecture

```
Telegram (webhook)
   → POST /tg  (FastAPI sur Modal)
   → process_update()  (spawn, synchrone dans le worker)
   → master_commands.py
        ├── /run F01  → github_actions.dispatch("F01") → f01_grimaldus.yml
        ├── /run F03  → github_actions.dispatch("F03") → f03_render.yml   (engine=modal)
        │              guidage Gemini                                     (engine=gemini)
        ├── /deploy   → github_actions.dispatch("DEPLOY") → f00_deploy.yml
        └── /statut   → github_actions.latest_for("F01"|"F03")
```

Webhook = **0 conteneur au repos** (pas de polling, pas de watchdog).

## Workflows déclenchés et leurs inputs

| Frégate | Fichier | Inputs envoyés |
|---|---|---|
| F01 | `f01b_grimaldus.yml` (F01B seul) | `run_id`, `mode` (gamma), `whisper_model` (medium) |
| F03 | `f03_render.yml` | `run_id`, `fps` (30), `composition` (CrusaderDelta), `total_frames`, `mode` |
| F04 | `f04_helbrecht.yml` | `run_id`, `mode` — exécute aussi le job `luther` (F05 strip) |
| deploy | `f00_deploy.yml` | `note` |

`run_id` = `CRS_<AAAAMMJJ_HHMM>` (généré au premier `/run`, mémorisé jusqu'au `/gate`).

## Secrets (noms uniquement, jamais de valeurs)

| Emplacement | Nom |
|---|---|
| Secret Modal | `crusader-telegram` |
| Variable secrète | `TELEGRAM_BOT_TOKEN` |
| Variable secrète | `TELEGRAM_ALLOWED_USER_ID` |
| Variables | `GITHUB_TOKEN` (PAT scope repo+workflow), `GITHUB_REPO` |
| Dict Modal | `crusader-config` |

⚠️ **Un seul bot par projet** : ne jamais réutiliser le token de MURUS / OMNIS.
Un token différent par projet (sinon HTTP 409).

## Dict `crusader-config` — état persistant

| Clé | Sens |
|---|---|
| `tg_webhook_secret` | secret partagé vérifié dans l'entête Telegram |
| `gate` | `ouvert` \| `valide` — gate humain F01→F03 |
| `engine` | `modal` \| `gemini` — moteur de F03 |
| `busy` | une frégate tourne |
| `run_id` | identifiant du run courant |
| `mode` | `gamma` \| `delta` \| `alpha` |
| `total_frames` | dernier `total_frames` utilisé pour F03 |

## Séquence canonique

```
1. /run F01              → dispatch Whisper (f01_grimaldus.yml)
2. /statut               → suivre le run jusqu'à ✅ success
3. /gate                 → l'opérateur vérifie timing.json + balises miniature
4. /oui                  → gate validé (autorise F03)
5. /engine modal         → (si besoin) choisir le moteur
6. /run F03 8030         → dispatch f03_render.yml (frames obligatoires)
7. /statut               → vérifier le rendu
8. /gate                 → l'opérateur vérifie le rendu
9. /oui                  → gate validé (autorise F04)
10. /run F04             → dispatch f04_helbrecht.yml (camouflage + F05 strip)
11. /statut              → vérifier clean_final.mp4
```

## Découpage F01A / F01B

- **F01A** (`crs_f01a.py` + viewer, côté Gemini/PC) : `audio_raw.mp3` → `audio_clean.mp3`
  + `silence_map.json`. Décision humaine des silences. **PAS piloté par Telegram.**
- **F01B** (`f01b_grimaldus.yml`, Modal/GH) : Whisper sur `audio_clean.mp3` → `timing.json`.
  **Piloté par /run F01.**

### Gardes du bot (corrigées)

1. `/run F01` tape **`f01b_grimaldus.yml`** (jamais `f01_grimaldus.yml`, qui referait les silences).
2. **Garde audio** : avant F01B, le bot vérifie que
   `{mode}/F01_GRIMALDUS/F01A_CASTELLAN_AUDIO/OUT/audio_clean.mp3` existe dans le repo ;
   sinon il refuse (`⛔ audio_clean.mp3 introuvable`).
3. **`total_frames` auto** : avant F03, le bot lit `timing.meta.total_frames` dans
   `{mode}/F01_GRIMALDUS/F01B_GRIMALDUS/OUT/timing.json` (même audio = même durée).
   Plus besoin de le taper (forçable par `/run F03 <frames>`).

## Whisper sur Modal + rotation de compte (pattern MURUS)

Deux apps Modal déployées par `deploy_all.py` :

| App | Rôle |
|---|---|
| **`crusader-transcribe`** (`modal_transcribe.py`) | Whisper faster-whisper → `timing.json` (schéma `crusader.timing.v1`) |
| **`crusader-bot-web`** (`modal_bot_web.py`) | le bot webhook Telegram |

### Où tourne Whisper

- **`/run F01` (défaut moteur `modal`)** : le bot lit `audio_clean.mp3` du repo (API Git Blobs),
  l'envoie en base64 à `crusader-transcribe.transcribe_upload`, récupère `timing.json` et
  **l'écrit dans le repo** à `{mode}/F01_GRIMALDUS/F01B_GRIMALDUS/OUT/timing.json`.
- `/f01 gha` : bascule sur GitHub Actions (`f01b_grimaldus.yml`) à la place.
- `/f01 modal` : revient au Whisper Modal.

### Rotation de compte Modal (`/token` + `/deploy`)

Quand un compte Modal gratuit épuise ses crédits :

```
/token ak-XXXX as-YYYY     → enregistre le token du NOUVEAU compte (Dict crusader-config)
/deploy                    → redéploie transcribe + bot sur ce nouveau compte (GH Actions)
```

Le bot lit `modal_token_id` / `modal_token_secret` dans `crusader-config` et les passe en
`inputs` du workflow `f00_deploy.yml`, qui les injecte en `MODAL_TOKEN_ID/SECRET` (surcharge
prioritaire sur les secrets du repo). Un PAT durable (`GH_PAT`) est aussi passé pour recréer
les secrets sur un compte neuf.

## Branche cible (`GITHUB_REF`)

Le client GitHub lit/dispatche sur `GITHUB_REF` (env secret) — défaut `main`.
Pour CRUSADER delta, régler `GITHUB_REF=delta-test3` dans le secret `crusader-telegram`.

## Le verrou `busy`

Pas de flag collant : `github_actions.busy_frigate()` lit le **statut GitHub réel** de
F01/F03/F04. Le verrou se lève tout seul dès qu'un run est `completed`.

## Déploiement

```
cd F00_MASTER_OF_WATCH/CODEBASE
python deploy_all.py
```
→ crée le secret `crusader-telegram`, déploie `modal_bot_web.py`, pose le webhook.
Déclenchable aussi depuis Telegram par `/deploy` (workflow `f00_deploy.yml`).

## Convention de nommage des secrets

Le préfixe `crusader-` est propre à ce projet :
- secret Modal : `crusader-telegram`
- Dict : `crusader-config`
- app Modal : `crusader-bot-web`

Aucune valeur de token n'est écrite dans les fichiers de ce dépôt.
