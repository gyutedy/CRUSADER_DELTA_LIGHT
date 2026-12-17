---
name: f01a-castellan-audio
description: >-
  Frégate F01A CASTELLAN-AUDIO de CRUSADER. Prépare l'audio avant la
  transcription : analyse les silences via FFmpeg (silencedetect), expose un
  viewer Flask pour que l'opérateur décide de les couper ou les garder, puis
  produit audio_clean.mp3 + silence_map.json + silence_decision.json. Tourne
  côté Gemini/PC (viewer humain), jamais sur Modal. Entrée de F01B (Whisper).
---

# F01A CASTELLAN-AUDIO — préparation audio

> *« Le fer ne questionne pas la forge. »*
> Cette frégate **forge l'audio propre** que F01B va transcrire et que F03 va muxer.
> **Un seul `audio_clean.mp3` canonique** sort d'ici — jamais retouché après.

## 1. Rôle

| | |
|---|---|
| **IN** | `audio_raw.mp3` (voix brute : fournie OU générée côté Gemini — voir SKILL racine §4) |
| **OUT** | `audio_clean.mp3` + `silence_map.json` + `silence_decision.json` |
| **Moteur** | Gemini / PC (viewer Flask + décision **humaine**) — **jamais** Modal |
| **Gate** | **humain** : l'opérateur décide de couper ou garder les silences |

## 2. Ce qu'elle fait (vérifié dans `crs_f01a.py`)

1. **Détecte** les silences : `ffmpeg -af silencedetect=noise=<threshold_db>dB:d=<min_duration>`.
   Défauts : `threshold_db = -40`, `min_duration = 0.5`.
2. **Expose un viewer Flask** (port `5001` par défaut) avec la forme d'onde et la liste des silences.
3. **L'opérateur** choisit `remove_silences` (true/false), ajuste le seuil, la durée min, la vitesse
   (`atempo`), puis clique « traiter ».
4. **Produit** :
   - `audio_clean.mp3` — silences coupés (`remove_silences`) OU copie brute de l'original,
   - `silence_map.json` — la liste des silences détectés + les paramètres utilisés,
   - `silence_decision.json` — la décision (`remove_silences`, `threshold_db`, `min_duration`, `speed`).

## 3. Lancer le viewer

```bash
python CODEBASE/crs_f01a.py --input IN/ --output OUT/ [--port 5001]
# puis ouvrir http://localhost:5001/
```

Endpoints exposés (JSON) : `/api/status`, `/api/waveform`, `/api/analyze`, `/api/process`.

## 4. Contrat de sortie (ce que F01B consomme)

`OUT/audio_clean.mp3` est **l'entrée stricte de F01B** (`f01b_grimaldus.yml` refuse de tourner
sans lui). Le `silence_map.json` accompagne `timing.json` pour la traçabilité.
`schema_version` : voir `REFERENCE.md`.

## 5. Règle d'or

- **F01A n'est JAMAIS automatique.** Le choix des silences est une décision opérateur (gate humain).
- Le `audio_clean.mp3` produit ici est **canonique** : F01B (Whisper) ET F03 (mux) lisent le
  **même** fichier → sous-titres et vidéo restent synchrones.
- Si la voix est générée « tight » par Gemini (sans longs silences), on peut laisser
  `remove_silences: false` : F01A sert alors juste de **dépôt canonique** de l'audio.

## 6. Fichiers

| Fichier | Rôle |
|---|---|
| `CODEBASE/crs_f01a.py` | serveur Flask + détection/traitement silences |
| `CODEBASE/crs_f01a_viewer.html` | viewer (forme d'onde + décisions) |
| `CODEBASE/generate_standalone_viewer.py` | génère un viewer HTML autonome |
| `f01a-audio-gemini/SKILL.md` | **sous-frégate Gemini** (le skill que Gemini Chat exécute) |
| `REFERENCE.md` | CLI, schéma JSON, sorties |
