"""Service local de capture (X1) : reçoit de l'extension Edge le HTML d'une page d'offre ouverte depuis Top Offres
et l'enregistre dans captures/<jour>/ avec ses métadonnées. Écoute sur 127.0.0.1 seulement ; origine d'extension
et jeton partagé exigés. Lancement : service_capture.bat."""
import secrets
import time
from datetime import datetime
from typing import Literal, Optional

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

import common

# --- Paramètres configurables ---
HOTE = "127.0.0.1"
PORT = common.PORT_SERVICE_CAPTURE
TAILLE_MAX_OCTETS = common.TAILLE_MAX_CAPTURE_MO * 1024 * 1024
EN_TETE_JETON = "X-Jeton-Capture"
CHEMINS_PROTEGES = ("/captures",)

app = FastAPI(title="Pilote de couverture : capture", docs_url=None, redoc_url=None, openapi_url=None)


class Capture(BaseModel):
    html: str
    url_finale: str
    titre_onglet: Optional[str] = None
    id_unique: Optional[str] = None
    rattachement: Literal["onglet", "choix_manuel", "aucun"] = "aucun"
    titre_carte: Optional[str] = None
    entreprise_carte: Optional[str] = None
    url_cliquee: Optional[str] = None
    navigateur: Optional[str] = None


def _refus(code, motif):
    print(f"[capture] refus {code} : {motif}")
    return JSONResponse(status_code=code, content={"statut": "refusee", "motif": motif})


@app.middleware("http")
async def controle_acces(request: Request, suite):
    """Origine, jeton et taille vérifiés avant la lecture du corps de la requête."""
    if request.url.path.startswith(CHEMINS_PROTEGES):
        origine = request.headers.get("origin", "")
        if not origine.startswith(common.PREFIXES_ORIGINE_CAPTURE):
            return _refus(403, f"origine non autorisée : {origine or 'absente'}")
        jeton = request.headers.get(EN_TETE_JETON, "")
        if not secrets.compare_digest(jeton.encode(), common.JETON_CAPTURE.encode()):
            return _refus(401, "jeton invalide")
        taille = request.headers.get("content-length", "")
        if not taille.isdigit() or int(taille) > TAILLE_MAX_OCTETS:
            return _refus(413, f"taille absente ou supérieure à {common.TAILLE_MAX_CAPTURE_MO} Mo")
    return await suite(request)


@app.get("/sante")
def sante():
    return {"statut": "ok", "port": PORT}


@app.post("/captures")
def enregistrer(capture: Capture):
    debut = time.perf_counter()
    maintenant = datetime.now()
    dossier = common.DOSSIER_CAPTURES / f"{maintenant:%Y-%m-%d}"
    dossier.mkdir(parents=True, exist_ok=True)
    cle = common.cle_cache(capture.id_unique) if capture.id_unique else "sans_offre"  # id_unique peut être une URL
    nom = f"{maintenant:%H%M%S}-{maintenant.microsecond // 1000:03d}_{cle}"

    (dossier / f"{nom}.html").write_text(capture.html, encoding="utf-8")
    meta = capture.model_dump(exclude={"html"})
    meta.update(date_capture=f"{maintenant:%Y-%m-%d %H:%M:%S}", taille_html=len(capture.html), fichier_html=f"{nom}.html")
    common.ecrire_json(dossier / f"{nom}.json", meta)

    print(f"[capture] {nom} | {capture.rattachement} | {capture.entreprise_carte or '?'} | "
          f"{capture.titre_carte or capture.titre_onglet or '?'} | {len(capture.html)} car. | "
          f"{time.perf_counter() - debut:.2f} s")
    return {"statut": "enregistree", "fichier": nom, "id_unique": capture.id_unique,
            "rattachement": capture.rattachement, "taille_html": len(capture.html)}


def main():
    if not common.JETON_CAPTURE:
        raise SystemExit("JETON_CAPTURE absent de pilot_coverage/.env : service non démarré")
    print(f"Service de capture sur http://{HOTE}:{PORT} -> {common.DOSSIER_CAPTURES}")
    uvicorn.run(app, host=HOTE, port=PORT, log_level="warning")


if __name__ == "__main__":
    main()