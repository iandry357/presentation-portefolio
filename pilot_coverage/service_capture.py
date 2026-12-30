"""Service local de capture (X1) : reçoit de l'extension Edge le HTML d'une page d'offre ouverte depuis Top Offres
et l'enregistre dans captures/<jour>/ avec ses métadonnées (HTML compressé en .html.gz). Extraction au clic (X2) :
description dans <nom>.txt, résumé dans le bloc « extraction » du .json et dans la réponse au popup. Offre France
Travail (lot B) : description lue dans BigQuery, sinon dans l'API (france_travail.py), résultat dans <nom>.ft.json,
résumé dans le bloc « france_travail ». Écoute sur 127.0.0.1 seulement ; origine d'extension et jeton partagé exigés.
Lancement : service_capture.bat."""
import gzip
import secrets
import time
from datetime import datetime
from typing import Literal, Optional

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

import common
import etat_offres
import extraction_sites
import fetch
import france_travail
import report

# --- Paramètres configurables ---
HOTE = "127.0.0.1"
PORT = common.PORT_SERVICE_CAPTURE
TAILLE_MAX_OCTETS = common.TAILLE_MAX_CAPTURE_MO * 1024 * 1024
TAILLE_MAX_AUTRES_OCTETS = 1024 * 1024  # corps des autres POST (état, avis)
EN_TETE_JETON = "X-Jeton-Capture"
CHEMINS_LIBRES = ("/sante",)  # toutes les autres routes : origine d'extension et jeton exigés
MAX_IDS_ETAT = 500

app = FastAPI(title="Pilote de couverture : capture", docs_url=None, redoc_url=None, openapi_url=None)
# Tableau de suivi d'usage (X5), recalculé à chaque appel ; POST comme les autres routes de lecture (en-tête Origin)
app.add_api_route("/suivi", report.calculer, methods=["POST"])


class Capture(BaseModel):
    html: str
    url_finale: str
    titre_onglet: Optional[str] = None
    id_unique: Optional[str] = None
    rattachement: Literal["onglet", "choix_manuel", "aucun"] = "aucun"
    titre_carte: Optional[str] = None
    entreprise_carte: Optional[str] = None
    source: Optional[str] = None  # source du mart (attribut data-source de la carte), absente sans rattachement
    url_cliquee: Optional[str] = None
    navigateur: Optional[str] = None


def _refus(code, motif):
    print(f"[capture] refus {code} : {motif}")
    return JSONResponse(status_code=code, content={"statut": "refusee", "motif": motif})


@app.middleware("http")
async def controle_acces(request: Request, suite):
    """Origine, jeton et taille (POST seulement) vérifiés avant la lecture du corps de la requête."""
    if request.url.path not in CHEMINS_LIBRES:
        origine = request.headers.get("origin", "")
        if not origine.startswith(common.PREFIXES_ORIGINE_CAPTURE):
            return _refus(403, f"origine non autorisée : {origine or 'absente'}")
        jeton = request.headers.get(EN_TETE_JETON, "")
        if not secrets.compare_digest(jeton.encode(), common.JETON_CAPTURE.encode()):
            return _refus(401, "jeton invalide")
        if request.method == "POST":
            maximum = TAILLE_MAX_OCTETS if request.url.path == "/captures" else TAILLE_MAX_AUTRES_OCTETS
            taille = request.headers.get("content-length", "")
            if not taille.isdigit() or int(taille) > maximum:
                return _refus(413, f"taille absente ou supérieure à {maximum // (1024 * 1024)} Mo")
    return await suite(request)


# --- État des offres, page d'avis (etat_offres.py) ---

class DemandeEtat(BaseModel):
    ids: list[str] = Field(max_length=MAX_IDS_ETAT)


class Avis(BaseModel):
    id_unique: str
    temps: Literal["aveugle", "corrige"]
    recommandation: Literal["forte", "moyenne", "faible"]
    score: int = Field(ge=0, le=100)
    commentaire: str = ""


@app.post("/etat")
def etat(demande: DemandeEtat):
    """Badges du Top du jour : capture, analyse, avis et expiration des offres affichées."""
    return etat_offres.etat(demande.ids)


# Routes de lecture en POST : Edge n'envoie pas d'en-tête Origin sur un GET depuis une page d'extension, et le
# contrôle d'accès l'exige.
class DemandeFiche(BaseModel):
    id_unique: str


@app.post("/offres")
def offres():
    """Liste de la page d'avis : toutes les offres capturées, la plus récente d'abord."""
    return etat_offres.liste_offres()


@app.post("/fiche")
def fiche(demande: DemandeFiche):
    """Fiche d'une offre (id_unique dans le corps : il peut être une URL)."""
    resultat = etat_offres.fiche(demande.id_unique)
    if resultat is None:
        return JSONResponse(status_code=404, content={"statut": "inconnue", "motif": "offre sans capture ni avis"})
    return resultat


@app.post("/avis")
def avis(a: Avis):
    try:
        enregistre = etat_offres.enregistrer_avis(a.id_unique, a.temps, a.recommandation, a.score, a.commentaire)
    except ValueError as e:
        return JSONResponse(status_code=400, content={"statut": "refuse", "motif": str(e)})
    print(f"[avis] {a.temps} | {a.recommandation} {a.score} | {a.id_unique[:80]}")
    return {"statut": "enregistre", "id_unique": a.id_unique, "avis": enregistre}


@app.get("/sante")
def sante():
    return {"statut": "ok", "port": PORT}


def _extraire(capture):
    """(bloc extraction, description, texte de page). Une erreur d'extraction n'empêche pas l'enregistrement."""
    debut = time.perf_counter()
    titre = capture.titre_carte or capture.titre_onglet or ""
    try:
        a = fetch.analyser_html(capture.html, titre, capture.url_finale)
    except Exception as e:
        return {"statut": "erreur", "erreur": f"{type(e).__name__} : {e}",
                "duree_s": round(time.perf_counter() - debut, 2)}, "", ""
    # Règle du site sans résultat (ex. France Travail sans bloc descriptif affiché) : bloc générique pris à sa place
    regle_en_echec = (extraction_sites.regle_pour(capture.url_finale) is not None
                      and not a["source_description"].startswith("site_"))
    extraction = {
        "statut": "ok" if a["description"] else "vide",
        "source_description": a["source_description"],
        "regle_en_echec": regle_en_echec,
        "longueur_description": a["longueur_description"],
        "longueur_page": len(a["texte_page"]),
        "titre_page": a["titre_page"],
        "score_titre": a["score_titre"],
        "titre_coherent": a["titre_coherent"],
        "offre_expiree": a["offre_expiree"],
        "a_verifier": a["longueur_description"] < common.MIN_DESCRIPTION or not a["titre_coherent"],
        "duree_s": round(time.perf_counter() - debut, 2),
    }
    return extraction, a["description"], a["texte_page"]


def _ecrire_texte(dossier, nom_fichier, texte):
    """Écrit le fichier texte s'il y a du texte ; renvoie son nom, ou None."""
    if not texte:
        return None
    (dossier / nom_fichier).write_text(texte, encoding="utf-8")
    return nom_fichier


@app.post("/captures")
def enregistrer(capture: Capture):
    debut = time.perf_counter()
    maintenant = datetime.now()
    dossier = common.DOSSIER_CAPTURES / f"{maintenant:%Y-%m-%d}"
    dossier.mkdir(parents=True, exist_ok=True)
    cle = common.cle_cache(capture.id_unique) if capture.id_unique else "sans_offre"  # id_unique peut être une URL
    nom = f"{maintenant:%H%M%S}-{maintenant.microsecond // 1000:03d}_{cle}"

    (dossier / f"{nom}.html.gz").write_bytes(gzip.compress(capture.html.encode("utf-8")))
    extraction, description, texte_page = _extraire(capture)
    fichier_texte = _ecrire_texte(dossier, f"{nom}.txt", description)
    fichier_page = _ecrire_texte(dossier, f"{nom}.page.txt", texte_page)

    # Offre France Travail : description par BigQuery, sinon par l'API (≈ 1 à 3 s de plus)
    ft = common.ft_id(capture.id_unique)
    resume_ft = None
    if ft:
        resultat_ft = france_travail.description_ft(ft)
        common.ecrire_json(dossier / f"{nom}.ft.json", resultat_ft)
        resume_ft = france_travail.resume(resultat_ft)

    meta = capture.model_dump(exclude={"html"})
    meta.update(date_capture=f"{maintenant:%Y-%m-%d %H:%M:%S}", taille_html=len(capture.html),
                fichier_html=f"{nom}.html.gz", fichier_texte=fichier_texte, fichier_page=fichier_page,
                extraction=extraction)
    if ft:
        meta.update(fichier_ft=f"{nom}.ft.json", france_travail=resume_ft)
    common.ecrire_json(dossier / f"{nom}.json", meta)

    if resume_ft:
        resume = (f"France Travail {resume_ft['statut']} {resume_ft['longueur_description']} car."
                  f"{' | ' + resume_ft['erreurs'][0][:120] if resume_ft['erreurs'] else ''}"
                  f"{' | règle en échec' if extraction.get('regle_en_echec') else ''}")
    elif extraction["statut"] == "erreur":
        resume = f"extraction en erreur : {extraction['erreur']}"
    else:
        resume = (f"{extraction['source_description'] or 'vide'} {extraction['longueur_description']} car."
                  f"{' | expirée' if extraction['offre_expiree'] else ''}"
                  f"{' | règle en échec' if extraction['regle_en_echec'] else ''}"
                  f"{' | à vérifier' if extraction['a_verifier'] else ''}")
    print(f"[capture] {nom} | {capture.rattachement} | {capture.source or '?'} | {capture.entreprise_carte or '?'} | "
          f"{capture.titre_carte or capture.titre_onglet or '?'} | {len(capture.html)} car. | {resume} | "
          f"{time.perf_counter() - debut:.2f} s")
    return {"statut": "enregistree", "fichier": nom, "id_unique": capture.id_unique,
            "rattachement": capture.rattachement, "taille_html": len(capture.html), "extraction": extraction,
            "france_travail": resume_ft}


def main():
    if not common.JETON_CAPTURE:
        raise SystemExit("JETON_CAPTURE absent de pilot_coverage/.env : service non démarré")
    print(f"Service de capture sur http://{HOTE}:{PORT} -> {common.DOSSIER_CAPTURES}")
    uvicorn.run(app, host=HOTE, port=PORT, log_level="warning")


if __name__ == "__main__":
    main()
