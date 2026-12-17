---
name: f00-master-of-watch-gemini
description: >-
  Comment piloter CRUSADER depuis Telegram quand on n'est pas dans l'ordinateur
  Gemini. Liste les commandes du bot F00, la séquence canonique F01 → gate → F03,
  et le comportement attendu de chaque commande.
---

# Piloter CRUSADER depuis Telegram

Le bot `F00_MASTER_OF_WATCH` ne sert qu'à **lancer et suivre deux frégates** :
**F01** (Whisper → `timing.json`) et **F03** (rendu, moteur `modal` ou `gemini`).

## Commandes

| Commande | Action |
|---|---|
| `/start` · `/aide` | présentation + liste |
| `/run F01` | lance Whisper (`f01_grimaldus.yml`) |
| `/gate` | montre l'état à valider (timing + balises) |
| `/oui` · `/non` | valide / rejette le gate |
| `/engine modal` · `/engine gemini` | choisit le moteur de F03 |
| `/run F03 [frames]` | lance le rendu (`f03_render.yml`) — frames requis si moteur modal |
| `/run F04` | lance la finalisation (`f04_helbrecht.yml`) + F05 LUTHER (strip) |
| `/statut` | état de F01, F03, F04 + dernier run GitHub |
| `/deploy` | redéploie le bot (GitHub Actions → Modal) |

## Séquence canonique

```
1. /run F01            → « Whisper lancé. »
2. /statut             → suivre jusqu'à ✅ success
3. /gate               → le veilleur montre timing + balises
4. /oui                → « Gate validé. »
5. /engine modal       → (optionnel) choisir le moteur
6. /run F03 8030       → « Rendu lancé. »
7. /statut             → vérifier le rendu
8. /gate → /oui        → valider le rendu
9. /run F04            → « Finalisation lancée (+ F05 strip). »
10. /statut            → vérifier clean_final.mp4
```

## Règles de pilotage

- **Une frégate à la fois** (`busy`).
- Le gate est **humain** : le veilleur ne valide jamais à ta place.
- Le moteur est choisi **par job**, pas de défaut caché.
- Aucun secret dans les réponses (noms de secrets uniquement).
