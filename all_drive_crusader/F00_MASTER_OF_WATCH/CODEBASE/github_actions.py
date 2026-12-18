#!/usr/bin/env python3
"""github_actions.py — exécuteur GitHub Actions du bot CRUSADER (F00_MASTER_OF_WATCH).

Rôle unique : déclencher les workflows des frégates PILOTÉES depuis Telegram
(F01_GRIMALDUS = Whisper, F03_SIGISMUND = rendu) et suivre leur avancement.

Aucune dépendance externe (stdlib uniquement) : tourne tel quel dans l'image Modal.

Prérequis : un PAT GitHub (scope `repo` + `workflow`) fourni via le secret Modal
`crusader-telegram` (variable GITHUB_TOKEN), jamais écrit dans le code.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.github.com"

# Workflows des frégates pilotées (nom de fichier dans .github/workflows/)
WORKFLOWS = {
    "F00": "f00_asset_fetch.yml", # F00 ASSET : JSON (name+url) -> télécharge images -> zip + rapport
    "F01": "f01b_matrix.yml",     # F01B matrice : split -> chunks Whisper parallèles -> concat timing.json
    "F03": "f03_render.yml",      # Remotion (Docker/Modal-like) -> vidéo
    "F04": "f04_helbrecht.yml",   # camouflage YouTube + F05 LUTHER (strip) -> clean_final.mp4
    "DEPLOY": "f00_deploy.yml",   # déploiement de CE bot sur Modal
}


class GithubError(RuntimeError):
    pass


class GithubActions:
    """Client minimal de l'API GitHub Actions (dispatch + suivi)."""

    def __init__(self, token: str, repo: str, ref: str = "main", prefix: str = ""):
        self.token = token.strip()
        self.repo = repo.strip()
        self.ref = ref
        # Préfixe des chemins de fichiers dans le repo (ex: "all_drive_crusader/")
        self.prefix = prefix.strip().strip("/")
        if self.prefix:
            self.prefix += "/"

    # --- bas niveau -----------------------------------------------------------
    def _req(self, method: str, path: str, data: dict | None = None):
        url = API + path
        body = json.dumps(data).encode() if data is not None else None
        req = urllib.request.Request(
            url,
            data=body,
            method=method,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "Content-Type": "application/json",
                "User-Agent": "crusader-master-of-watch",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                raw = resp.read()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:300]
            raise GithubError(f"HTTP {exc.code} sur {path} : {detail}") from exc

    # --- dispatch -------------------------------------------------------------
    def _latest_run_id(self, workflow_file: str) -> int | None:
        data = self._req(
            "GET",
            f"/repos/{self.repo}/actions/workflows/{workflow_file}/runs?per_page=1",
        )
        runs = data.get("workflow_runs") or []
        return runs[0]["id"] if runs else None

    def dispatch(self, frigate: str, inputs: dict) -> int:
        """Déclenche le workflow d'une frégate et rend l'id du run créé."""
        wf = WORKFLOWS.get(frigate.upper())
        if not wf:
            raise GithubError(f"frégate inconnue : {frigate}")

        before = self._latest_run_id(wf)
        self._req(
            "POST",
            f"/repos/{self.repo}/actions/workflows/{wf}/dispatches",
            {"ref": self.ref, "inputs": {k: str(v) for k, v in inputs.items()}},
        )
        # retrouver le run qu'on vient de créer (GitHub met ~2-10 s à l'enregistrer)
        for _ in range(20):
            time.sleep(3)
            rid = self._latest_run_id(wf)
            if rid and rid != before:
                return rid
        raise GithubError("workflow déclenché mais run introuvable")

    # --- suivi ----------------------------------------------------------------
    def run_status(self, run_id: int) -> dict:
        """Rend {status, conclusion, html_url} d'un run."""
        d = self._req("GET", f"/repos/{self.repo}/actions/runs/{run_id}")
        return {
            "status": d.get("status"),
            "conclusion": d.get("conclusion"),
            "html_url": d.get("html_url"),
            "name": d.get("name"),
        }

    def busy_frigate(self) -> str | None:
        """Nom de la frégate pilotée dont un run est encore actif, sinon None.

        Se base sur le statut GitHub RÉEL (jamais un flag collant) :
        le verrou se lève tout seul dès que le run est terminé.
        """
        actifs = {"queued", "in_progress", "waiting", "requested", "pending"}
        for fr in ("F00", "F01", "F03", "F04"):
            st = self.latest_for(fr)
            if st and st.get("status") in actifs:
                return fr
        return None

    def latest_for(self, frigate: str) -> dict | None:
        """Dernier run d'une frégate (avec son statut). Tolère l'absence de workflow (404)."""
        wf = WORKFLOWS.get(frigate.upper())
        if not wf:
            return None
        try:
            data = self._req(
                "GET",
                f"/repos/{self.repo}/actions/workflows/{wf}/runs?per_page=1",
            )
        except GithubError:
            return None
        runs = data.get("workflow_runs") or []
        if not runs:
            return None
        r = runs[0]
        return {
            "id": r["id"],
            "status": r.get("status"),
            "conclusion": r.get("conclusion"),
            "html_url": r.get("html_url"),
            "created_at": r.get("created_at"),
        }


    # --- lecture de fichiers du repo (garde + auto total_frames) ---------------
    def _contents(self, path: str) -> dict | None:
        full = self.prefix + path
        try:
            return self._req(
                "GET",
                f"/repos/{self.repo}/contents/{urllib.parse.quote(full)}?ref={self.ref}",
            )
        except GithubError:
            return None

    def file_exists(self, path: str) -> bool:
        """Vrai si le fichier existe dans le repo (GARDE avant dispatch).

        Fonctionne aussi pour les gros fichiers (>1 Mo) : l'API Contents renvoie
        alors les métadonnées sans le contenu, mais `type == 'file'` reste vrai.
        """
        d = self._contents(path)
        return bool(d) and d.get("type") in ("file", "symlink")

    def read_json_file(self, path: str) -> dict | None:
        """Lit et parse un fichier JSON du repo (ex: timing.json -> total_frames)."""
        import base64

        d = self._contents(path)
        if not d or d.get("type") != "file":
            return None
        content = d.get("content", "")
        if not content:
            return None
        try:
            return json.loads(base64.b64decode(content))
        except Exception:  # noqa: BLE001
            return None

    def read_file_bytes(self, path: str) -> bytes | None:
        """Lit un fichier binaire du repo, même > 1 Mo (via l'API Git Blobs)."""
        import base64

        d = self._contents(path)
        if not d or d.get("type") != "file":
            return None
        content = d.get("content", "")
        if content:
            try:
                return base64.b64decode(content)
            except Exception:  # noqa: BLE001
                return None
        sha = d.get("sha")
        if not sha:
            return None
        try:
            blob = self._req("GET", f"/repos/{self.repo}/git/blobs/{sha}")
            return base64.b64decode(blob.get("content", ""))
        except GithubError:
            return None

    def put_bytes(self, path: str, data: bytes, message: str = "update") -> bool:
        """Écrit un fichier binaire dans le repo (ex: audio_clean.mp3 uploadé)."""
        import base64

        payload = {
            "message": message,
            "content": base64.b64encode(data).decode("ascii"),
            "branch": self.ref,
        }
        existing = self._contents(path)
        if existing and existing.get("sha"):
            payload["sha"] = existing["sha"]
        full = self.prefix + path
        try:
            self._req("PUT", f"/repos/{self.repo}/contents/{urllib.parse.quote(full)}", payload)
            return True
        except GithubError as exc:
            print("[put_bytes] erreur:", exc, flush=True)
            return False

    def put_file(self, path: str, text: str, message: str = "update") -> bool:
        """Écrit/écrase un fichier texte dans le repo (commit sur la branche)."""
        import base64

        payload = {
            "message": message,
            "content": base64.b64encode(text.encode("utf-8")).decode("ascii"),
            "branch": self.ref,
        }
        existing = self._contents(path)
        if existing and existing.get("sha"):
            payload["sha"] = existing["sha"]
        full = self.prefix + path
        try:
            self._req("PUT", f"/repos/{self.repo}/contents/{urllib.parse.quote(full)}", payload)
            return True
        except GithubError:
            return False


    def list_artifacts(self, run_id: int) -> list:
        """Liste les artifacts d'un run."""
        try:
            d = self._req("GET", f"/repos/{self.repo}/actions/runs/{run_id}/artifacts")
            return d.get("artifacts", []) or []
        except GithubError:
            return []

    def download_artifact_zip(self, artifact_id: int) -> bytes | None:
        """Télécharge l'archive zip d'un artifact (redirection GitHub->Azure).

        IMPORTANT : sur la redirection vers Azure (URL signée), il FAUT retirer le
        header Authorization, sinon Azure répond 403 et urllib renvoie 0 octet.
        """

        class _NoAuthRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                newreq = super().redirect_request(req, fp, code, msg, headers, newurl)
                if newreq is not None:
                    for h in ("Authorization", "authorization"):
                        try:
                            newreq.remove_header(h)
                        except Exception:  # noqa: BLE001
                            pass
                return newreq

        req = urllib.request.Request(
            f"{API}/repos/{self.repo}/actions/artifacts/{artifact_id}/zip",
            headers={
                "Authorization": f"Bearer {self.token}",
                "Accept": "application/vnd.github+json",
                "User-Agent": "crusader-master-of-watch",
            },
        )
        try:
            opener = urllib.request.build_opener(_NoAuthRedirect)
            with opener.open(req, timeout=600) as r:
                return r.read()
        except Exception as exc:  # noqa: BLE001
            print("[artifact] download err:", repr(exc), flush=True)
            return None


# Traduction d'un statut GitHub en texte court pour Telegram
def human_status(st: dict | None) -> str:
    if not st:
        return "aucun run"
    status = st.get("status")
    concl = st.get("conclusion")
    if status == "completed":
        icon = "✅" if concl == "success" else "❌"
        return f"{icon} {concl}"
    return f"⏳ {status}"
