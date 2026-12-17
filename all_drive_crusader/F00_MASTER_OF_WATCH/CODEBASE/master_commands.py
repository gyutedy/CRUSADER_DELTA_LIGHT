"""master_commands.py — table des commandes du bot CRUSADER (F00_MASTER_OF_WATCH).

Seules les frégates PILOTÉES depuis Telegram apparaissent ici :
    F01_GRIMALDUS   — Whisper  : audio -> timing.json (mot-à-mot)
    F03_SIGISMUND   — rendu    : roadmap+timing -> vidéo (moteur modal | gemini)

Aucun secret en clair : tout vient des secrets Modal / GitHub Actions.
"""
from __future__ import annotations

# Frégates pilotables (le bot ne fait QUE ça)
FRIGATES = {
    "F01": "F01_GRIMALDUS — Whisper, audio -> timing.json",
    "F03": "F03_SIGISMUND — rendu Remotion / Gemini -> vidéo",
    "F04": "F04_HELBRECHT — camouflage YouTube + F05 LUTHER (strip) -> clean_final.mp4",
}

# Le gate humain est OBLIGATOIRE entre F01 (timing validé) et F03 (rendu).
GATE_AFTER = "F01"

# Moteurs de rendu possibles pour F03
ENGINES = ("modal", "gemini")

COMMANDS = {
    "/start":  "Présentation du projet CRUSADER",
    "/aide":   "Liste des commandes",
    "/run":    "Lancer une frégate : /run F01 | /run F03 [frames] | /run F04",
    "/engine": "Choisir le moteur de F03 : /engine modal | /engine gemini",
    "/f01":    "Où tourne Whisper : /f01 modal | /f01 gha",
    "/token":  "Rotation compte Modal : /token ak-XXXX as-YYYY (puis /deploy)",
    "/gate":   "Afficher l'état à valider (timing + balises)",
    "/oui":    "Valider le gate et autoriser F03",
    "/non":    "Rejeter le gate (retour F01)",
    "/statut": "État de F01 et F03 + dernier run GitHub",
    "/deploy": "Redéployer le bot sur Modal (GitHub Actions)",
}


def parse_run(text: str) -> tuple[str | None, dict]:
    """Analyse '/run F0X [args]'. Rend (code_frégate|None, inputs).

    - /run F01            -> {"mode": cfg_mode}
    - /run F03            -> {} (le total_frames vient de la config)
    - /run F03 8030       -> {"total_frames": 8030}
    """
    parts = text.strip().split()
    if len(parts) < 2 or parts[0].lower() != "/run":
        return None, {}
    key = parts[1].upper()
    if key not in FRIGATES:
        return None, {}
    extra = parts[2:]
    inputs: dict = {}
    if key == "F03" and extra and extra[0].isdigit():
        inputs["total_frames"] = int(extra[0])
    return key, inputs


def needs_gate(key: str) -> bool:
    """Vrai si lancer cette frégate exige d'abord le gate humain."""
    return GATE_AFTER == "F01" and key != "F01"


def help_text() -> str:
    lines = ["*CRUSADER — F00 Master of Watch*", ""]
    for cmd, desc in COMMANDS.items():
        lines.append(f"{cmd} — {desc}")
    lines.append("")
    lines.append("Frégates pilotées :")
    for key, desc in FRIGATES.items():
        lines.append(f"  {key} — {desc}")
    lines.append("")
    lines.append("Séquence : /run F01 → /gate → /oui → /run F03")
    return "\n".join(lines)
