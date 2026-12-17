"""Contrôle du format d'annotation unique : spans, codes, statuts, boîtes, écriture (split de contrôle)."""
from pipeline.config import ECRITURES, ERREURS_MAX_RAPPORT, XFUND_SPLIT_CONTROLE

CHAMPS_DOC = ("id", "jeu", "split", "version_taxonomie", "texte", "entites")


def valider(docs: list, tax: dict) -> dict:
    erreurs, ids = [], set()

    def err(doc_id, message):
        erreurs.append(f"{doc_id} : {message}")

    for d in docs:
        did = d.get("id")
        manquants = [c for c in CHAMPS_DOC if c not in d]
        if manquants:
            err(did, f"champs manquants {manquants}")
            continue
        if did in ids:
            err(did, "identifiant en double")
        ids.add(did)
        if d["version_taxonomie"] != tax["version"]:
            err(did, f"version de taxonomie {d['version_taxonomie']} != {tax['version']}")
        texte = d["texte"]
        controle = d["jeu"] == "xfund" and d["split"] == XFUND_SPLIT_CONTROLE

        if controle and d.get("ecriture") not in ECRITURES:
            err(did, f"écriture du formulaire non taguée ({d.get('ecriture')})")

        for e in d["entites"]:
            ou = f"entité [{e.get('debut')}:{e.get('fin')}]"
            if not (0 <= e["debut"] < e["fin"] <= len(texte)) or texte[e["debut"]:e["fin"]] != e["texte"]:
                err(did, f"{ou} span incohérent avec le texte")
            if e["statut"] not in tax["statuts_annotation"]:
                err(did, f"{ou} statut absent ou inconnu ({e['statut']}, origine {e.get('origine')})")
            elif e["statut"] == "sensible":
                if e["code"] not in tax["codes"]:
                    err(did, f"{ou} valeur sensible sans code valide ({e['code']}, origine {e.get('origine')})")
                elif e["famille"] != tax["codes"][e["code"]]["famille"]:
                    err(did, f"{ou} famille {e['famille']} incohérente avec {e['code']}")
            elif e["code"] is not None:
                err(did, f"{ou} code {e['code']} sur une valeur {e['statut']}")
            if controle and d.get("ecriture") == "mixte" and e["statut"] == "sensible" \
                    and e.get("ecriture") not in ("manuscrit", "imprime"):
                err(did, f"{ou} formulaire mixte : écriture du champ {e.get('id_champ')} non taguée")

        for m in d.get("mots", []):
            x0, y0, x1, y1 = m["boite"]
            if not (x0 <= x1 and y0 <= y1):
                err(did, f"mot « {m['texte']} » boîte invalide {m['boite']}")
            if texte[m["debut"]:m["fin"]] != m["texte"]:
                err(did, f"mot « {m['texte']} » span incohérent")

    return {"documents": len(docs), "nb_erreurs": len(erreurs), "erreurs": erreurs[:ERREURS_MAX_RAPPORT]}
