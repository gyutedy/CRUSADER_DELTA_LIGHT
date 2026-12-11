# REFERENCE — CRUSADER DELTA LIGHT

> Complément de `SKILL.md`. Gemini lit ces deux fichiers à la racine du dossier importé.
> Ce dossier ne contient **aucune donnée** : tout est dans Drive, sauf `all_drive/` qui est
> le paquet d'initialisation à uploader une fois.

## Dossier

```
CRUSADER_DELTA_LIGHT/
├── SKILL.md        # le bras armé complet (à importer dans Gemini)
├── REFERENCE.md    # ce fichier
└── all_drive/      # TOUT le dépôt delta-test3, à uploader dans Drive une fois
    ├── README.md
    ├── .github/workflows/            ← 7 workflows (F00, F01, F01b, F03, F04…)
    ├── F00_ASSET_FORGE/              ← CANVAS + BANK_C + CODEBASE + index
    ├── alpha/  beta/  gamma/         ← les 3 générations complètes
    ├── TRACKING/                     ← logs + delta-test3-results.md
    └── _MODELE/                      ← modèles de référence (hors dépôt)
        ├── timing_modele.json
        └── roadmap_modele.json
```

**Dans `gamma/` (la génération validée) :**

```
gamma/
├── crs_ledger.json                              ← le ledger du run réel
├── DELTA_TECH_NOTE.md                           ← spec historique (périmée)
├── METAPROMPTS/META_01_SCRIPT.md · META_02_VISUELS.md
├── F01_GRIMALDUS/F01B_GRIMALDUS/OUT/timing.json ← vrai timing Whisper (348 Ko)
├── F01_GRIMALDUS/F01B_GRIMALDUS/OUT/audio_clean.mp3
├── F02_CASTELLAN/OUT/roadmap.json               ← SANS bloc miniature
├── F02_PREVIEW/src/MiniatureEditor.jsx          ← L'ÉDITEUR DE BALISES (23 Ko)
├── F03_SIGISMUND/CODEBASE/src/DeltaMain.jsx     ← LE RENDERER (7,6 Ko)
├── F03_SIGISMUND/CODEBASE/public/roadmap.json   ← AVEC bloc miniature (11 Mo)
└── SHARED/IN/{audio_raw.mp3, sfx/, images/ (30 visuels)}
```

**BANQUES EXCLUES volontairement** (trop lourdes, inutiles au rendu) :

| Banque | Contenu | Poids |
|---|---|---|
| `BANK_A_CHARACTERS` | personnages | ~0 Mo |
| `BANK_B_NATURE` | 287 images nature | 174 Mo |
| `BANK_D_CLIPS` | 50 clips vidéo (ouragans) | 395 Mo |

Elles restent dans le dépôt `kioka8877-ux/CRUSADER` (`delta-test3`) si besoin.

## Origine exacte

Tout vient de `gyutedy/PERTURABO`… non : de **`kioka8877-ux/CRUSADER`**, branche
**`delta-test3`**, préfixe `gamma/` (source de `delta/` sur `main`), validée le 2026-07-15.

| Élément | Emplacement dans `all_drive/` |
|---|---|
| Le renderer (autorité) | `gamma/F03_SIGISMUND/CODEBASE/src/DeltaMain.jsx` |
| L'éditeur de balises | `gamma/F02_PREVIEW/src/MiniatureEditor.jsx` |
| Roadmap AVEC `miniature` | `gamma/F03_SIGISMUND/CODEBASE/public/roadmap.json` |
| Timing réel Whisper | `gamma/F01_GRIMALDUS/F01B_GRIMALDUS/OUT/timing.json` |
| Ledger du run | `gamma/crs_ledger.json` |
| Visuels (30) | `gamma/SHARED/IN/images/` |
| Audio source + sfx | `gamma/SHARED/IN/` |
| Workflows | `.github/workflows/` |
| `_MODELE/timing_modele.json` | `gamma/F01_GRIMALDUS/F01B_GRIMALDUS/OUT/timing.json` |
| `_MODELE/roadmap_modele.json` | `gamma/F02_CASTELLAN/OUT/roadmap.json` |

**Aucun fichier source n'a été modifié.** Nouveau dépôt public sur `gyutedy`.

## Le système de balises (résumé fidèle, vérifié dans le code)

Source de vérité : **`F03_SIGISMUND/CODEBASE/src/DeltaMain.jsx`** (rendu) et
**`F02_PREVIEW/src/MiniatureEditor.jsx`** (éditeur).

> ⚠️ La clé est **`miniature`**. `thumbnail_plan` n'existe dans **aucun** `roadmap.json`
> du dépôt (vérifié sur les 10 fichiers). `ThumbnailSequence.jsx` est du **code mort**.

```json
"miniature": {
  "file": "thumbnail.jpeg",
  "thumbnailURL": "data:image/jpeg;base64,...",
  "transition_frames": 45,
  "intro_duration": 60,
  "zoom_level": 2.5,
  "chapters": [{
    "id": 1, "label": "Tropical Storm", "start_segment": 1,
    "imageURL": "data:image/jpeg;base64,...", "imageName": "thumbnail.jpeg",
    "crop": {"x1":0.0105,"y1":0.0037,"x2":0.2905,"y2":0.1600},
    "waypoints": [],
    "fragment": "data:image/png;base64,...",
    "isDiagonal": false,
    "announce_start_frame": 35, "announce_end_frame": 49,
    "announce_start": 1.17, "announce_end": 1.63
  }]
}
```

- `crop` : **obligatoire**, `{x1,y1,x2,y2}` normalisé 0-1.
- **Chapitre 1** : `crop` = rectangle cible du **zoom** ; `waypoints` = `[]`.
- **Chapitres 2+** : `crop` = zone découpée ; `waypoints` = **2 points dans le crop**,
  caméra **pan** wp1 → wp2.
- `fragment` : le PNG découpé (data URL).
- `start_segment` : **index dans `timing.json.segments[]`** (Whisper, F01).
- `announce_start_frame` / `announce_end_frame` : **source de vérité du timing**
  de l'annonce ; repli = `start_segment` + `intro_duration`.
- `zoom_level` : 2.5 · `transition_frames` : 45 · `intro_duration` : 60.
- `validated_by_magos: true` = gate humain (toi), jamais automatique.

**Qui produit `miniature` ?** Le **viewer** (F02_PREVIEW), pas F02_CASTELLAN.
Le `roadmap.json` de `F02_CASTELLAN/OUT/` n'a pas de bloc `miniature` ;
le fichier final est celui de `F03_SIGISMUND/CODEBASE/public/roadmap.json`.

## Les deux systèmes distincts (ne pas confondre)

| Système | Où | Rôle |
|---|---|---|
| **Balises / `miniature`** | miniature | caméra **entre chapitres** (zoom ch.1, pan ch.2+) |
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
