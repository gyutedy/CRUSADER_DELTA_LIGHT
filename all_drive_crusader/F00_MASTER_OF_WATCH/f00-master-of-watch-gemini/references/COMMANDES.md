# COMMANDES — F00_MASTER_OF_WATCH (CRUSADER)

## Séquence canonique

```
1. /run F01     → l'audio est déjà dans le repo (SHARED/IN/audio_raw.mp3) ;
                  le bot déclenche f01_grimaldus.yml (Whisper)
2. /statut      → suivre le run GitHub jusqu'à ✅ success
3. /gate        → l'opérateur vérifie timing.json (mot-à-mot) + les balises miniature
4. /oui         → gate validé (autorise F03)   (ou /non → retour F01)
5. /engine modal|gemini → choix du moteur de rendu (si besoin)
6. /run F03 8030 → dispatch f03_render.yml (frames obligatoires si moteur modal)
7. /statut      → vérifier le rendu
8. /gate → /oui → valider le rendu avant finalisation
9. /run F04     → dispatch f04_helbrecht.yml (camouflage + F05 LUTHER strip)
10. /statut     → vérifier clean_final.mp4
```

## Réponses attendues

| Commande | Réponse du veilleur |
|---|---|
| `/run F01` | « 🔧 F01 GRIMALDUS lancé (Whisper). run_id : `CRS_…` · Run GitHub : `<id>` » |
| `/gate` | rappel : valider `timing.json` + balises `miniature`, puis `/oui` ou `/non` |
| `/oui` | « ✅ Gate validé. Tu peux lancer /run F03. » |
| `/non` | « ❌ Gate rejeté. Retour vers F01 (/run F01). » |
| `/engine modal` | « ✅ Moteur F03 = modal. » |
| `/engine gemini` | « ✅ Moteur F03 = gemini. » |
| `/run F03 8030` | « 🎬 F03 SIGISMUND lancé (moteur modal). frames : 8030 · Run GitHub : `<id>` » |
| `/run F03` (gemini) | « 🎬 Moteur Gemini : rendu dans l'ordinateur Gemini (séquences 1 min + FFmpeg). » |
| `/run F04` | « 🎞️ F04 HELBRECHT lancé. F05 LUTHER (strip métadonnées) s'exécute automatiquement après. » |
| `/statut` | gate, moteur, occupé (live), run_id + statut F01/F03/F04 + URL des runs |
| `/deploy` | « 🚀 Déploiement GitHub Actions → Modal lancé. » |

## Règles de pilotage

- **Une frégate à la fois.**
- Le gate est **humain** : jamais le veilleur ne valide à ta place.
- Le moteur est choisi **par job**, pas par défaut global.
- Aucun secret dans les réponses (noms de secrets uniquement).

## Noms de secrets (jamais de valeurs)

- Secret Modal : `crusader-telegram`
- Dict Modal : `crusader-config` (`tg_webhook_secret`, `gate`, `engine`, `busy`, `run_id`, `mode`, `total_frames`)
- Secrets GitHub Actions : `MODAL_TOKEN_ID`, `MODAL_TOKEN_SECRET`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_ALLOWED_USER_ID`, `GH_PAT`
