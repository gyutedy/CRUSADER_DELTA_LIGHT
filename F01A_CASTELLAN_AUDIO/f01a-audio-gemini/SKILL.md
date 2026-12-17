---
name: f01a-castellan-audio-gemini
description: >-
  Sous-frégate Gemini de F01A CASTELLAN-AUDIO. Comment orchestrer la préparation
  audio depuis Gemini Chat : présenter les silences détectés, laisser l'opérateur
  décider (couper/garder), puis produire l'audio_clean.mp3 canonique. Gemini ne
  code pas : il guide l'opérateur et lit les contrats JSON.
---

# F01A — pilotage depuis Gemini

Tu es la **sous-frégate Gemini** de F01A. Tu ne lances pas ffmpeg toi-même : tu
**orchestres** la préparation audio et tu **présentes** les décisions à l'opérateur.

## Ce que tu reçois / produis

- **Reçois** : `audio_raw.mp3` (voix brute, fournie ou générée).
- **Produis (via le viewer F01A / l'outil)** : `audio_clean.mp3` + `silence_map.json`
  + `silence_decision.json`.

## Procédure

1. **Vérifie** la présence de `audio_raw.mp3` (dossier `IN/`).
2. **Analyse** : détecte les silences (`threshold_db = -40`, `min_duration = 0.5`).
   Présente la liste à l'opérateur (tableau : début, fin, durée).
3. **Demande la décision** :
   - Faut-il **couper** les silences (`remove_silences: true`) ou **garder** l'audio tel quel
     (`false`) ?
   - Ajuster le seuil / la durée min / la vitesse si besoin.
4. **Attends** l'accord de l'opérateur (`/oui`).
5. **Produis** `audio_clean.mp3` (coupe ou copie) + écris `silence_map.json` et
   `silence_decision.json`.
6. **Annonce** : « `audio_clean.mp3` prêt (durée X s). Tu peux lancer F01B (Whisper). »

## Règles

- **Décision humaine obligatoire** sur les silences — jamais toi-même.
- Ne modifie **jamais** l'`audio_clean.mp3` après F01B (le `timing.json` deviendrait faux).
- Si la voix est « tight » (sans longs silences), propose directement `remove_silences: false` :
  F01A sert alors de simple **dépôt canonique** de l'audio.

## Références

- `references/PROCEDURE.md` — la procédure détaillée + contrats JSON.
- Le skill DEV de la frégate : `../SKILL.md`.
