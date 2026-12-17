# F01A — PROCÉDURE (Gemini)

## Séquence

```
1. Vérifier IN/audio_raw.mp3
2. Analyser les silences  (threshold_db=-40, min_duration=0.5)
3. Présenter le tableau des silences à l'opérateur
4. Demander : couper (true) ou garder (false) ? + ajustements (seuil/durée/vitesse)
5. /oui  → produire
6. Écrire OUT/audio_clean.mp3 + silence_map.json + silence_decision.json
7. Annoncer la durée → autoriser F01B (Whisper)
```

## Contrat `silence_decision.json`

```json
{ "remove_silences": false, "threshold_db": -40, "min_duration": 0.5, "speed": 0.9 }
```

## Contrat `silence_map.json`

```jsonc
{ "threshold_db": -40, "min_duration": 0.5,
  "silences": [ { "start": 12.34, "end": 13.10, "duration": 0.76 } ] }
```

## Sortie canonique

`OUT/audio_clean.mp3` = **entrée stricte de F01B**. F01B échoue sans lui. F03 muxe le
**même** fichier → audio/vidéo synchrones.

## Interdits

- Couper/garder les silences **sans** validation opérateur.
- Re-générer ou re-traiter `audio_clean.mp3` **après** F01B (casserait `timing.json`).
