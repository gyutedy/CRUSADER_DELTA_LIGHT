# F01A CASTELLAN-AUDIO — REFERENCE (DEV)

## Schéma

`schema_version` : `crusader.f01a.audio.v1`

## CLI

```
python CODEBASE/crs_f01a.py --input <IN/> --output <OUT/> [--viewer <html>] [--port 5001]
```

| Argument | Requis | Défaut | Sens |
|---|---|---|---|
| `--input` | oui | — | dossier contenant `audio_raw.mp3` |
| `--output` | oui | — | dossier recevant `audio_clean.mp3` |
| `--viewer` | non | `crs_f01a_viewer.html` (à côté du script) | chemin du viewer HTML |
| `--port` | non | `5001` | port Flask |

## Paramètres de traitement (défauts)

| Paramètre | Défaut | Sens |
|---|---|---|
| `threshold_db` | `-40` | seuil de détection des silences |
| `min_duration` | `0.5` | durée minimale d'un silence (s) |
| `speed` | `0.9` | vitesse `atempo` appliquée (compression temporelle) |
| `remove_silences` | `false` | couper les silences ou garder l'audio |

## Fichiers d'entrée / sortie

```
IN/audio_raw.mp3
OUT/audio_clean.mp3       ← entrée de F01B (Whisper) + mux F03
OUT/silence_map.json
OUT/silence_decision.json
```

## `silence_decision.json` (exemple réel)

```json
{
  "remove_silences": false,
  "threshold_db": -40,
  "min_duration": 0.5,
  "speed": 0.9
}
```

## `silence_map.json`

```jsonc
{
  "threshold_db": -40,
  "min_duration": 0.5,
  "silences": [ { "start": 12.34, "end": 13.10, "duration": 0.76 } ]
}
```

## Endpoints du viewer (Flask)

| Route | Méthode | Rôle |
|---|---|---|
| `/` | GET | viewer HTML |
| `/api/status` | GET | état (audio présent, durée) |
| `/api/waveform` | GET | pics de forme d'onde (300 échantillons) |
| `/api/analyze` | GET | détecte les silences (`threshold_db`, `min_duration`) |
| `/api/process` | POST | applique la décision → écrit `audio_clean.mp3` + `silence_map.json` |

## Dépendances

- `flask >= 2.0`
- `ffmpeg` / `ffprobe` installés sur le système

## Rapport avec les autres frégates

- **Amont** : `audio_raw.mp3` (fourni par l'opérateur OU généré côté Gemini, SKILL racine §4).
- **Aval** : **F01B_GRIMALDUS** (`f01b_grimaldus.yml`) — lit `OUT/audio_clean.mp3` et produit
  `timing.json`. F01B **échoue** si `audio_clean.mp3` est absent.
- Le même `audio_clean.mp3` est muxé par **F03** → audio/vidéo synchrones garantis.

## Décisions / dette

- Le choix des silences reste **humain** (gate) — jamais automatisé par Telegram.
- `speed` (atempo) modifie la durée : si on change la vitesse APRÈS F01B, le `timing.json`
  ne correspond plus → **ne jamais re-traiter l'audio après F01B**.
