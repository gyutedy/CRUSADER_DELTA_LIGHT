#!/usr/bin/env python3
"""modal_files.py — serveur de fichiers CRUSADER (hébergement des vidéos F03/F04).

POURQUOI
    Telegram bot API plafonne à 50 Mo : impossible d'envoyer un mp4 de ~100 Mo.
    On héberge le fichier sur un Volume Modal + endpoint ASGI, et le bot envoie
    le LIEN direct sur Telegram (clic → téléchargement).

ENDPOINTS
    POST /upload   (multipart "file")  -> {"id": nom, "size": octets, "url": ...}
    GET  /dl/<nom>                     -> le fichier (téléchargement direct)

URL publique : <web_url>/dl/<nom>  (web_url résolu par le bot via get_web_url)

Déploiement :
    python -m modal deploy modal_files.py
"""
import modal

APP_NAME = "crusader-files"

app = modal.App(APP_NAME)
volume = modal.Volume.from_name("crusader-files", create_if_missing=True)

image = modal.Image.debian_slim(python_version="3.12").pip_install("fastapi[standard]")

_MEDIA = {
    ".mp4": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm",
    ".json": "application/json", ".zip": "application/zip", ".png": "image/png",
}


@app.function(image=image, volumes={"/files": volume}, timeout=600)
@modal.asgi_app()
def api():
    import os

    from fastapi import FastAPI, File, UploadFile
    from fastapi.responses import FileResponse

    web = FastAPI()

    @web.get("/")
    def root():
        return {"ok": True, "service": APP_NAME}

    @web.post("/upload")
    async def upload(file: UploadFile = File(...)):
        os.makedirs("/files", exist_ok=True)
        name = os.path.basename(file.filename or "file.bin")
        dest = os.path.join("/files", name)
        with open(dest, "wb") as fh:
            fh.write(await file.read())
        volume.commit()
        return {"id": name, "size": os.path.getsize(dest)}

    @web.get("/dl/{name}")
    async def dl(name: str):
        path = os.path.join("/files", os.path.basename(name))
        if not os.path.isfile(path):
            return {"error": "not found"}
        ext = os.path.splitext(name)[1].lower()
        return FileResponse(path, media_type=_MEDIA.get(ext, "application/octet-stream"), filename=name)

    return web
