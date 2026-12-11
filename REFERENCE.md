# REFERENCE — CRUSADER DELTA LIGHT

> Complément de `SKILL.md`. Gemini lit ces deux fichiers à la racine du dossier importé.
> Ce dossier ne contient **aucune donnée** : tout est dans Drive, sauf `all_drive/` qui est
> le paquet d'initialisation à uploader une fois.

## Dossier

```
CRUSADER_DELTA_LIGHT/
├── SKILL.md        # le bras armé complet (à importer dans Gemini)
├── REFERENCE.md    # ce fichier
└── all_drive/      # à uploader dans Drive une seule fois
    ├── README_UPLOAD.md
    ├── DELTA_TECH_NOTE.md     ← LE contrat des balises (source autoritaire)
    ├── META_01_SCRIPT.md      ← balisage [mot], 2-3 s/ligne
    ├── META_02_VISUELS.md     ← noms MM_SS_mmm.png, overlays, intensité
    ├── ThumbnailSequence.jsx  ← spring + zoom 2.5 (code réel)
    ├── WorldScene.jsx         ← capsules sinusoïdales
    ├── TacticalArrow.jsx      ← flèche Bézier vers le teaser
    ├── timing_modele.json     ← vrai timing Whisper
    └── roadmap_modele.json    ← vrai roadmap avec validated_by_magos
```

## Origine exacte

Tout vient de `gyutedy/PERTURABO`… non : de **`kioka8877-ux/CRUSADER`**, branche
**`delta-test3`**, préfixe `gamma/` (source de `delta/` sur `main`), validée le 2026-07-15.

| Fichier copié | Chemin source |
|---|---|
| `DELTA_TECH_NOTE.md` | `gamma/DELTA_TECH_NOTE.md` |
| `META_01_SCRIPT.md` | `gamma/METAPROMPTS/META_01_SCRIPT.md` |
| `META_02_VISUELS.md` | `gamma/METAPROMPTS/META_02_VISUELS.md` |
| `ThumbnailSequence.jsx` | `gamma/F03_SIGISMUND/CODEBASE/src/components/` |
| `WorldScene.jsx` | idem |
| `TacticalArrow.jsx` | idem |
| `timing_modele.json` | `beta/F03_SIGISMUND/CODEBASE/public/timing.json` |
| `roadmap_modele.json` | `gamma/F02_CASTELLAN/OUT/roadmap.json` |

**Aucun fichier source n'a été modifié.** Nouveau dépôt public sur `gyutedy`.

## Le système de balises (résumé fidèle)

Les balises sont des **waypoints sur la miniature**, pas sur les visuels de narration.
Elles produisent `roadmap.json → thumbnail_plan.chapters[]` :

```json
{ "id": 1, "label": "Rope", "start_segment": 0, "waypoint": {"x":0.18,"y":0.72} }
```

- `x`, `y` : **coordonnées normalisées 0-1** (clic dans le viewer d'origine).
- `start_segment` : **index dans `timing.json.segments[]`** (Whisper, F01).
- `transition_frames` : 45 par défaut.
- Caméra : `spring({mass:0.4, stiffness:210, damping:14})`, zoom cible **2.5**,
  fondu **4 frames**, depuis `waypoint[i-1]` (ou 0.5/0.5 au premier).
- `validated_by_magos: true` = gate humain (toi), jamais automatique.

## Les deux systèmes distincts (ne pas confondre)

| Système | Où | Rôle |
|---|---|---|
| **Balises / `thumbnail_plan`** | miniature | caméra **entre chapitres** (zoom sur icône) |
| **Ancres / `WorldScene`** | monde 2D | caméra **pendant** la narration (capsules sinusoïdales) |

Les deux coexistent dans un chapitre : balise d'abord, narration ensuite.

## Chemins Drive

```
MonDrive/CRUSADER_DELTA/
├── IN/script.json        ← du monde YouTube (cerveau)
├── IN/audio_clean.mp3    ← fourni ou généré
├── F01_OUT/timing.json
├── F02_OUT/roadmap.json
├── IMAGES/               ← MM_SS_mmm.png
├── THUMBNAIL/thumbnail.png
├── SEQUENCES/            ← séquences 1 min
└── OUT/                  ← youtube_final.mp4, clean_final.mp4
```

## Moteurs

| Étape | Moteur | Raison |
|---|---|---|
| Script | YouTube / Gemini | cerveau |
| Whisper → timing | **Modal / GH Actions** | mot-à-mot réel |
| Balises + visuels | Gemini (vision) | montre, attend `/oui` |
| Rendu court | Gemini | séquences 1 min |
| Rendu long | Modal (Remotion) ou Gemini assemblé | au choix, jamais les deux |
| Post-prod | Gemini / Modal | loudnorm + strip |

## Règle §8 — étanchéité

Le script est créé par **YouTube**. La transcription est faite **ici** par F01 avec son
propre Whisper sur Modal. Aucun partage de skill entre mondes. Voir `CODEX.md` §8.

## Vérification

`python check_codex.py .` — DoD du Codex (si le dossier est converti en projet Codex).

## Doctrine

> *« Le fer ne questionne pas la forge. Il prend la forme du moule. »*
> *« Tu ne copies jamais les mots. Tu copies la structure. »*
