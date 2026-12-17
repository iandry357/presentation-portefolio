"""ai4privacy-fr -> format d'annotation unique (correspondance de taxonomie, fusion des adresses contiguës)."""
import re
from collections import Counter

from pipeline.collectors import ai4privacy
from pipeline.config import AI4P_SEPARATEUR_FUSION
from pipeline.transformation.taxonomie import famille


def convertir(tax: dict) -> tuple[list, dict]:
    corresp = tax["correspondances"]["ai4privacy"]
    ignorees = tax["correspondances"].get("ai4privacy_ignorees", {})
    stats = {"conservees": Counter(), "ignorees": Counter(), "inconnues": Counter(),
             "fusions_adresse": 0, "spans_incoherents": 0}
    docs = []

    for i, ex in enumerate(ai4privacy.lire()):
        texte = ex["texte"]
        entites = []
        for s in sorted(ex["spans"], key=lambda s: (s["start"], s["end"])):
            etiquette, debut, fin = s["label"], s["start"], s["end"]
            if etiquette not in corresp:
                if etiquette not in ignorees:
                    stats["inconnues"][etiquette] += 1
                    continue
                stats["ignorees"][etiquette] += 1
                if 0 <= debut < fin <= len(texte) and (not s.get("value") or texte[debut:fin] == s["value"]):
                    # gardée au statut neutre : une détection posée dessus n'est ni un vrai ni un faux positif
                    entites.append({"debut": debut, "fin": fin, "texte": texte[debut:fin], "code": None,
                                    "famille": None, "statut": "neutre", "origine": f"ai4privacy:{etiquette}"})
                continue
            if not (0 <= debut < fin <= len(texte)) or (s.get("value") and texte[debut:fin] != s["value"]):
                stats["spans_incoherents"] += 1
                continue
            code = corresp[etiquette]
            stats["conservees"][etiquette] += 1
            prec = entites[-1] if entites else None
            if (prec and code == "ADRESSE" and prec["code"] == "ADRESSE"
                    and re.match(AI4P_SEPARATEUR_FUSION, texte[prec["fin"]:debut])):
                prec["fin"] = fin
                prec["texte"] = texte[prec["debut"]:fin]
                prec["origine"] += f"+{etiquette}"
                stats["fusions_adresse"] += 1
                continue
            entites.append({"debut": debut, "fin": fin, "texte": texte[debut:fin], "code": code,
                            "famille": famille(tax, code), "statut": "sensible",
                            "origine": f"ai4privacy:{etiquette}"})

        docs.append({"id": f"ai4privacy_fr_{i:05d}", "jeu": "ai4privacy", "split": "echantillon",
                     "version_taxonomie": tax["version"], "texte": texte, "entites": entites})

    stats = {k: dict(v.most_common()) if isinstance(v, Counter) else v for k, v in stats.items()}
    return docs, stats
